// Records the demo of docs/demo.md: drives the app in an installed Chrome, keeps the frames the
// DevTools screencast sends, and encodes them to a video in the same browser. Needs no extra software.
// Usage: node scripts/record-demo.mjs <out.mp4> "<region>" "<objective>"
// The stack and the frontend must be running; DEMO_BASE_URL defaults to http://localhost:3000.
import { mkdir, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";

import { chromium } from "@playwright/test";

const [out, region = "Northern California", objective] = process.argv.slice(2);
if (!out || !objective) {
  console.error('Usage: node scripts/record-demo.mjs <out.mp4> "<region>" "<objective>"');
  process.exit(1);
}
const BASE_URL = process.env.DEMO_BASE_URL ?? "http://localhost:3000";
const VIEWPORT = { width: 1440, height: 810 };
const VIDEO = { width: 1280, height: 720 };
// Low enough that two minutes stay under 10 MB, high enough for the UI text.
const BITS_PER_SECOND = 550_000;
// GPU flags so the headless browser can draw the globe with WebGL.
const ARGS = ["--enable-gpu", "--ignore-gpu-blocklist", "--use-angle=d3d11"];

const pause = (seconds) => new Promise((done) => setTimeout(done, seconds * 1000));

/** Drives one mission from objective to report, pausing where the presenter would be talking. */
async function presentMission(page) {
  const started = Date.now();
  const mark = (what) => console.log(`${((Date.now() - started) / 1000).toFixed(0).padStart(4)} s  ${what}`);
  const detail = page.getByRole("region", { name: "Mission detail" });
  const show = async (name, seconds) => {
    await detail.getByRole("region", { name, exact: true }).evaluate((el) =>
      el.scrollIntoView({ block: "start", behavior: "smooth" }),
    );
    await pause(seconds);
  };

  mark("globe");
  await pause(9);

  mark("missions page");
  await page.getByRole("link", { name: "Missions" }).click();
  await pause(3);
  await page.getByLabel("Objective").pressSequentially(objective, { delay: 35 });
  if (region !== "Northern California") {
    await page.getByRole("combobox", { name: "Region" }).click();
    await page.getByRole("option", { name: region }).click();
  }
  await pause(1);
  await page.getByRole("button", { name: "Create mission" }).click();

  mark("agents planning");
  const approve = page.getByRole("button", { name: "Approve plan" });
  await approve.waitFor({ timeout: 180_000 });
  mark("plan ready");
  await pause(3);
  await show("Plan", 10);
  await approve.click();

  mark("executing");
  await page.getByRole("button", { name: "Replay captures" }).waitFor({ timeout: 120_000 });
  await detail.getByRole("region", { name: "Report", exact: true }).waitFor({ timeout: 120_000 });
  await show("Captures", 5);
  mark("replay");
  await page.getByRole("button", { name: "Replay captures" }).click();
  await pause(14);
  mark("capture inspector");
  await page.getByRole("table", { name: "Captures" }).getByRole("row").nth(1).click();
  await pause(8);

  mark("report");
  await show("Report", 7);
  await detail.getByRole("heading", { name: "Narrative" }).evaluate((el) =>
    el.scrollIntoView({ block: "center", behavior: "smooth" }),
  );
  await pause(8);

  mark("audit trail");
  await show("Audit trail", 3);
  await page.getByRole("table", { name: "Audit events" }).getByRole("button").nth(1).click();
  await pause(7);
  mark("end");
}

/** Records `presentMission` as JPEG frames with the time each was drawn, in seconds. */
async function captureFrames(browser) {
  const context = await browser.newContext({ viewport: VIEWPORT, reducedMotion: "no-preference" });
  const page = await context.newPage();
  await page.goto(BASE_URL);
  // Start once the fleet and the fires are on the globe.
  await page.getByText(/[1-9]\d* hotspots/).waitFor({ timeout: 90_000 });
  await pause(4);

  const frames = [];
  const session = await context.newCDPSession(page);
  session.on("Page.screencastFrame", ({ data, metadata, sessionId }) => {
    frames.push({ data: Buffer.from(data, "base64"), at: metadata.timestamp });
    session.send("Page.screencastFrameAck", { sessionId }).catch(() => {});
  });
  await session.send("Page.startScreencast", {
    format: "jpeg",
    quality: 80,
    maxWidth: VIDEO.width,
    maxHeight: VIDEO.height,
    everyNthFrame: 5,
  });
  await presentMission(page);
  await session.send("Page.stopScreencast");
  await context.close();
  return frames;
}

/** Plays the frames onto a canvas at their own times and records the canvas. */
async function encode(browser, frames) {
  const page = await browser.newPage();
  await page.route("http://demo.local/**", (route) => {
    const frame = /frame\/(\d+)/.exec(route.request().url());
    return frame
      ? route.fulfill({ contentType: "image/jpeg", body: frames[Number(frame[1])].data })
      : route.fulfill({ contentType: "text/html", body: "<canvas></canvas>" });
  });
  await page.goto("http://demo.local/");
  const times = frames.map((frame) => frame.at - frames[0].at);
  const result = await page.evaluate(
    async ({ times, size, bitsPerSecond }) => {
      const canvas = document.querySelector("canvas");
      Object.assign(canvas, size);
      const draw = canvas.getContext("2d");
      const load = async (i) => {
        const image = new Image();
        image.src = `http://demo.local/frame/${i}`;
        await image.decode();
        return image;
      };
      const type = ["video/mp4;codecs=avc1", "video/webm;codecs=vp9", "video/webm"].find((t) =>
        MediaRecorder.isTypeSupported(t),
      );
      const recorder = new MediaRecorder(canvas.captureStream(12), {
        mimeType: type,
        videoBitsPerSecond: bitsPerSecond,
      });
      const chunks = [];
      recorder.ondataavailable = (event) => chunks.push(event.data);
      const stopped = new Promise((done) => (recorder.onstop = done));
      let next = await load(0);
      recorder.start(1000);
      const start = performance.now();
      for (let i = 0; i < times.length; i += 1) {
        const image = next;
        const wait = times[i] * 1000 - (performance.now() - start);
        if (wait > 0) await new Promise((done) => setTimeout(done, wait));
        draw.drawImage(image, 0, 0, canvas.width, canvas.height);
        if (i + 1 < times.length) next = await load(i + 1);
      }
      await new Promise((done) => setTimeout(done, 1500));
      recorder.stop();
      await stopped;
      const url = await new Promise((done) => {
        const reader = new FileReader();
        reader.onload = () => done(reader.result);
        reader.readAsDataURL(new Blob(chunks, { type }));
      });
      return { type, base64: url.slice(url.indexOf("base64,") + 7) };
    },
    { times, size: VIDEO, bitsPerSecond: BITS_PER_SECOND },
  );
  await page.close();
  return { type: result.type, data: Buffer.from(result.base64, "base64"), seconds: times.at(-1) };
}

const browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL || "chrome", args: ARGS });
try {
  const frames = await captureFrames(browser);
  console.log(`captured ${frames.length} frames`);
  const video = await encode(browser, frames);
  const path = resolve(out);
  await mkdir(dirname(path), { recursive: true });
  await writeFile(path, video.data);
  console.log(
    `wrote ${path}: ${video.type}, ${video.seconds.toFixed(0)} s, ${(video.data.length / 1e6).toFixed(1)} MB`,
  );
} finally {
  await browser.close();
}
