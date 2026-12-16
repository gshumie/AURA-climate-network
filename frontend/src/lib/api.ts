import type {
  CarbonBiodiversityMetrics,
  ContagionReport,
  DiagnosticReport,
  DispatchRoutePlan,
  NodeDetailResponse,
  SimulationStatus,
  SpatialBioGraph,
  StressInjectionRequest,
} from "./types";

const rawApiUrl =
  process.env.NEXT_PUBLIC_AURA_API_URL?.trim() || "http://127.0.0.1:8000";

export const AURA_API_URL = rawApiUrl.replace(/\/+$/, "");

function deriveWsUrl(apiUrl: string): string {
  if (apiUrl.startsWith("https://")) {
    return `wss://${apiUrl.slice("https://".length)}/ws/telemetry`;
  }
  if (apiUrl.startsWith("http://")) {
    return `ws://${apiUrl.slice("http://".length)}/ws/telemetry`;
  }
  return "ws://127.0.0.1:8000/ws/telemetry";
}

export const AURA_WS_URL = (
  process.env.NEXT_PUBLIC_AURA_WS_URL?.trim() || deriveWsUrl(AURA_API_URL)
).replace(/\/+$/, "");

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  try {
    const res = await fetch(`${AURA_API_URL}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
      cache: "no-store",
    });
    if (!res.ok) {
      const text = await res.text().catch(() => res.statusText);
      throw new Error(`API ${res.status}: ${text}`);
    }
    return (await res.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

export async function fetchHealth(): Promise<{
  status: string;
  network_name: string;
  node_count: number;
  edge_count: number;
  current_step: number;
  total_steps: number;
  is_playing: boolean;
}> {
  return requestJson("/health");
}

export async function fetchGraph(): Promise<{
  graph: SpatialBioGraph;
  contagion: ContagionReport;
}> {
  return requestJson("/api/v1/graph");
}

export async function fetchNodeDetail(nodeId: string): Promise<NodeDetailResponse> {
  return requestJson(`/api/v1/nodes/${encodeURIComponent(nodeId)}`);
}

export async function fetchSimulationStatus(): Promise<SimulationStatus> {
  return requestJson("/api/v1/simulation/status");
}

export async function stepSimulation(steps = 1): Promise<SimulationStatus> {
  return requestJson("/api/v1/simulation/step", {
    method: "POST",
    body: JSON.stringify({ steps }),
  });
}

export async function playSimulation(): Promise<SimulationStatus> {
  return requestJson("/api/v1/simulation/play", { method: "POST" });
}

export async function pauseSimulation(): Promise<SimulationStatus> {
  return requestJson("/api/v1/simulation/pause", { method: "POST" });
}

export async function resetSimulation(): Promise<SimulationStatus> {
  return requestJson("/api/v1/simulation/reset", { method: "POST" });
}

export async function injectStress(
  req: StressInjectionRequest
): Promise<SimulationStatus> {
  return requestJson("/api/v1/simulation/inject", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

export async function fetchRemediationPlans(): Promise<DispatchRoutePlan> {
  return requestJson("/api/v1/remediation/plans");
}

export async function dispatchRemediation(
  targetNodeIds?: string[]
): Promise<DispatchRoutePlan> {
  return requestJson("/api/v1/remediation/dispatch", {
    method: "POST",
    body: JSON.stringify({ target_node_ids: targetNodeIds ?? null }),
  });
}

export async function fetchResilienceMetrics(): Promise<CarbonBiodiversityMetrics> {
  return requestJson("/api/v1/resilience");
}

export async function fetchLatestReport(): Promise<DiagnosticReport> {
  return requestJson("/api/v1/reports/latest");
}
