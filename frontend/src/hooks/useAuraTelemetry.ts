"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AURA_WS_URL,
  dispatchRemediation,
  fetchGraph,
  fetchLatestReport,
  fetchNodeDetail,
  fetchRemediationPlans,
  fetchResilienceMetrics,
  fetchSimulationStatus,
  injectStress,
  pauseSimulation,
  playSimulation,
  resetSimulation,
  stepSimulation,
} from "@/lib/api";
import type {
  CarbonBiodiversityMetrics,
  ContagionReport,
  DiagnosticReport,
  DispatchRoutePlan,
  NodeDetailResponse,
  SpatialBioGraph,
  StressInjectionRequest,
  TelemetryStreamFrame,
  WaveformPoint,
} from "@/lib/types";

export type ConnectionMode = "connecting" | "websocket" | "rest-fallback" | "offline";

export function useAuraTelemetry(selectedNodeId: string | null) {
  const [connectionMode, setConnectionMode] = useState<ConnectionMode>("connecting");
  const [error, setError] = useState<string | null>(null);
  const [graph, setGraph] = useState<SpatialBioGraph | null>(null);
  const [contagion, setContagion] = useState<ContagionReport | null>(null);
  const [waveforms, setWaveforms] = useState<Record<string, WaveformPoint[]>>({});
  const [stepIndex, setStepIndex] = useState(0);
  const [totalSteps, setTotalSteps] = useState(0);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [isPlaying, setIsPlaying] = useState(true);
  const [nodeDetail, setNodeDetail] = useState<NodeDetailResponse | null>(null);
  const [resilience, setResilience] = useState<CarbonBiodiversityMetrics | null>(null);
  const [remediationPlan, setRemediationPlan] = useState<DispatchRoutePlan | null>(null);
  const [latestReport, setLatestReport] = useState<DiagnosticReport | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const fallbackTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const refreshFromRest = useCallback(async () => {
    try {
      const [{ graph: g, contagion: c }, status, plan, resMetrics] = await Promise.all([
        fetchGraph(),
        fetchSimulationStatus(),
        fetchRemediationPlans(),
        fetchResilienceMetrics(),
      ]);
      setGraph(g);
      setContagion(c);
      setStepIndex(status.current_step);
      setTotalSteps(status.total_steps);
      setElapsedSec(status.elapsed_sec);
      setIsPlaying(status.is_playing);
      setRemediationPlan(plan);
      setResilience(resMetrics);
      setError(null);
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backend unreachable");
      return false;
    }
  }, []);

  // Fetch detailed DSP + Edge ML readouts whenever selected node or step changes
  useEffect(() => {
    if (!selectedNodeId) {
      setNodeDetail(null);
      return;
    }
    let cancelled = false;
    fetchNodeDetail(selectedNodeId)
      .then((detail) => {
        if (!cancelled) setNodeDetail(detail);
      })
      .catch(() => {
        /* keep previous detail on transient fetch hiccup */
      });
    return () => {
      cancelled = true;
    };
  }, [selectedNodeId, stepIndex]);

  useEffect(() => {
    let unmounted = false;

    const startRestFallback = () => {
      if (fallbackTimerRef.current) return;
      setConnectionMode("rest-fallback");
      refreshFromRest().then((ok) => {
        if (!ok && !unmounted) setConnectionMode("offline");
      });
      fallbackTimerRef.current = setInterval(async () => {
        const ok = await refreshFromRest();
        if (!unmounted) {
          setConnectionMode(ok ? "rest-fallback" : "offline");
        }
      }, 2000);
    };

    const stopRestFallback = () => {
      if (fallbackTimerRef.current) {
        clearInterval(fallbackTimerRef.current);
        fallbackTimerRef.current = null;
      }
    };

    const connectWs = () => {
      if (unmounted) return;
      try {
        const ws = new WebSocket(`${AURA_WS_URL}?interval_sec=0.9&auto_advance=true`);
        wsRef.current = ws;

        ws.onopen = () => {
          if (unmounted) return;
          stopRestFallback();
          setConnectionMode("websocket");
          setError(null);
          fetchSimulationStatus()
            .then((s) => {
              if (!unmounted) setIsPlaying(s.is_playing);
            })
            .catch(() => {});
        };

        ws.onmessage = (ev) => {
          if (unmounted) return;
          try {
            const frame = JSON.parse(ev.data) as TelemetryStreamFrame;
            setGraph(frame.graph);
            setContagion(frame.contagion);
            setWaveforms(frame.latest_waveforms);
            setStepIndex(frame.step_index);
            setTotalSteps(frame.total_steps);
            setElapsedSec(frame.elapsed_sec);
            if (frame.resilience) setResilience(frame.resilience);
            if (frame.remediation_plan) setRemediationPlan(frame.remediation_plan);
            setError(null);
          } catch {
            /* ignore malformed frame */
          }
        };

        ws.onerror = () => {
          if (!unmounted) startRestFallback();
        };

        ws.onclose = () => {
          if (unmounted) return;
          startRestFallback();
          reconnectTimerRef.current = setTimeout(connectWs, 3000);
        };
      } catch {
        startRestFallback();
        reconnectTimerRef.current = setTimeout(connectWs, 3000);
      }
    };

    connectWs();

    return () => {
      unmounted = true;
      stopRestFallback();
      if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [refreshFromRest]);

  const handleStep = useCallback(
    async (steps = 1) => {
      try {
        const s = await stepSimulation(steps);
        setStepIndex(s.current_step);
        setTotalSteps(s.total_steps);
        setElapsedSec(s.elapsed_sec);
        setIsPlaying(s.is_playing);
        await refreshFromRest();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Backend unreachable");
      }
    },
    [refreshFromRest]
  );

  const handlePlayPause = useCallback(async () => {
    try {
      const s = isPlaying ? await pauseSimulation() : await playSimulation();
      setIsPlaying(s.is_playing);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backend unreachable");
    }
  }, [isPlaying]);

  const handleReset = useCallback(async () => {
    try {
      const s = await resetSimulation();
      setStepIndex(s.current_step);
      setElapsedSec(s.elapsed_sec);
      await refreshFromRest();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backend unreachable");
    }
  }, [refreshFromRest]);

  const handleInject = useCallback(
    async (req: StressInjectionRequest) => {
      try {
        const s = await injectStress(req);
        setStepIndex(s.current_step);
        setElapsedSec(s.elapsed_sec);
        await refreshFromRest();
        if (selectedNodeId) {
          const d = await fetchNodeDetail(selectedNodeId);
          setNodeDetail(d);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Backend unreachable");
      }
    },
    [refreshFromRest, selectedNodeId]
  );

  const handleDispatchRemediation = useCallback(
    async (targetNodeIds?: string[]) => {
      try {
        const plan = await dispatchRemediation(targetNodeIds);
        setRemediationPlan(plan);
        await refreshFromRest();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Backend unreachable");
      }
    },
    [refreshFromRest]
  );

  const handleLoadReport = useCallback(async () => {
    const rpt = await fetchLatestReport();
    setLatestReport(rpt);
    return rpt;
  }, []);

  return {
    connectionMode,
    error,
    graph,
    contagion,
    waveforms,
    stepIndex,
    totalSteps,
    elapsedSec,
    isPlaying,
    nodeDetail,
    resilience,
    remediationPlan,
    latestReport,
    actions: {
      step: handleStep,
      togglePlayPause: handlePlayPause,
      reset: handleReset,
      inject: handleInject,
      refresh: refreshFromRest,
      dispatchRemediation: handleDispatchRemediation,
      loadReport: handleLoadReport,
    },
  };
}
