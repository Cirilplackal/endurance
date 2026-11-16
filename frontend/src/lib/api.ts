// Typed client for the backend routes the frontend uses. See docs/contracts.md, section 6.
import type { FleetResponse, FleetSatellite, HealthResponse, SimClockResponse } from "@/types/fleet";
import type { Bbox, HotspotsResponse } from "@/types/hotspot";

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

/** Fetches `path` and returns the parsed JSON, or throws an ApiError. */
async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { signal });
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
