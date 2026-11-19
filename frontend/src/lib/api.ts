// Typed client for the backend routes the frontend uses. See docs/contracts.md, section 6.
import type { FleetResponse, FleetSatellite, HealthResponse, SimClockResponse } from "@/types/fleet";
import type { Bbox, HotspotsResponse } from "@/types/hotspot";
import type {
  CreateMissionBody,
  DecisionBody,
  Mission,
  MissionListResponse,
  AuditListResponse,
  ObservationListResponse,
} from "@/types/mission";

/** Base URL of the backend; set NEXT_PUBLIC_API_URL in `.env`. */
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** A failed request: the backend's `{ error: { code, message } }`, or a network failure. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Sends a request to `path` and returns the parsed JSON, or throws an ApiError. */
async function requestJson<T>(
  method: "GET" | "POST",
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      signal,
      ...(body === undefined
        ? {}
        : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError("The backend did not answer.", "unreachable", 0);
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      error?: { code?: string; message?: string };
    } | null;
    throw new ApiError(
      body?.error?.message ?? `Request failed with status ${response.status}.`,
      body?.error?.code ?? "http_error",
      response.status,
    );
  }
  return (await response.json()) as T;
}

/** Fetches `path` and returns the parsed JSON, or throws an ApiError. */
function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return requestJson("GET", path, undefined, signal);
}

/** GET /health. */
export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return getJson("/health", signal);
}

/** GET /fleet; `atMin` replays a sim time in minutes. */
export function getFleet(atMin?: number, signal?: AbortSignal): Promise<FleetResponse> {
  const query = atMin === undefined ? "" : `?at=${encodeURIComponent(atMin)}`;
  return getJson(`/fleet${query}`, signal);
}

/** GET /fleet/{id}; the satellite also carries `sim_time_min`. */
export function getSatellite(
  id: number,
  signal?: AbortSignal,
): Promise<FleetSatellite & { sim_time_min: number }> {
  return getJson(`/fleet/${id}`, signal);
}

/** GET /sim/clock. */
export function getSimClock(signal?: AbortSignal): Promise<SimClockResponse> {
  return getJson("/sim/clock", signal);
}

/** GET /hotspots?bbox=...: refreshes that region and returns its hotspots. */
export function getHotspots(bbox: Bbox, signal?: AbortSignal): Promise<HotspotsResponse> {
  return getJson(`/hotspots?bbox=${bbox.join(",")}`, signal);
}

/** POST /missions: stores the mission and starts planning; answers 202 with it. */
export function createMission(body: CreateMissionBody, signal?: AbortSignal): Promise<Mission> {
  return requestJson("POST", "/missions", body, signal);
}

/** GET /missions: newest first. */
export function getMissions(signal?: AbortSignal): Promise<MissionListResponse> {
  return getJson("/missions", signal);
}

/** GET /missions/{id}. */
export function getMission(id: number, signal?: AbortSignal): Promise<Mission> {
  return getJson(`/missions/${id}`, signal);
}

/** GET /missions/{id}/observations: the mission captures in time order. */
export function getObservations(
  id: number,
  signal?: AbortSignal,
): Promise<ObservationListResponse> {
  return getJson(`/missions/${id}/observations`, signal);
}

/** GET /missions/{id}/audit: everything recorded about the mission, in order. */
export function getAudit(id: number, signal?: AbortSignal): Promise<AuditListResponse> {
  return getJson(`/missions/${id}/audit`, signal);
}

/** The URL of the server-sent event stream of a mission, for `EventSource`. */
export function missionEventsUrl(id: number): string {
  return `${API_URL}/missions/${id}/events`;
}

/** POST /missions/{id}/decision: approve or reject a mission awaiting approval. */
export function decideMission(
  id: number,
  body: DecisionBody,
  signal?: AbortSignal,
): Promise<Mission> {
  return requestJson("POST", `/missions/${id}/decision`, body, signal);
}
