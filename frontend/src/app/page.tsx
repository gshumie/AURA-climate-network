"use client";

import React, { useEffect, useState } from "react";
import { ControlBar } from "@/components/ControlBar";
import { NodeInspector } from "@/components/NodeInspector";
import { RemediationPanel } from "@/components/RemediationPanel";
import { SpatialTwin3D } from "@/components/SpatialTwin3D";
import { useAuraTelemetry } from "@/hooks/useAuraTelemetry";

export default function AuraDashboardPage() {
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>("AURA-NODE-01");
  const [focusStressedOnly, setFocusStressedOnly] = useState(false);
  const [showSatelliteBbox, setShowSatelliteBbox] = useState(true);

  const {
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
    actions,
  } = useAuraTelemetry(selectedNodeId);

  useEffect(() => {
    if (graph && (!selectedNodeId || !graph.nodes[selectedNodeId])) {
      const firstId = Object.keys(graph.nodes).sort()[0];
      if (firstId) setSelectedNodeId(firstId);
    }
  }, [graph, selectedNodeId]);

  const activeWaveform = selectedNodeId ? waveforms[selectedNodeId] ?? [] : [];

  return (
    <main className="mx-auto flex min-h-screen max-w-[1600px] flex-col gap-4 p-4">
      <ControlBar
        networkName={graph?.network_name ?? "AURA-Cascadia-Testbed-01"}
        connectionMode={connectionMode}
        stepIndex={stepIndex}
        totalSteps={totalSteps}
        elapsedSec={elapsedSec}
        isPlaying={isPlaying}
        resilienceIndex={contagion?.network_resilience_index ?? 1.0}
        focusStressedOnly={focusStressedOnly}
        showSatelliteBbox={showSatelliteBbox}
        onTogglePlayPause={actions.togglePlayPause}
        onStep={() => actions.step(1)}
        onReset={actions.reset}
        onToggleFocusStressed={() => setFocusStressedOnly((v) => !v)}
        onToggleSatelliteBbox={() => setShowSatelliteBbox((v) => !v)}
      />

      {error && connectionMode === "offline" && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-950/40 px-4 py-2 text-xs text-rose-200">
          Backend offline ({error}). Start Phase 3 API with:{" "}
          <code className="font-mono text-cyan-300">
            python -m aura.cli.run_phase3 --host 127.0.0.1 --port 8000
          </code>
        </div>
      )}

      <div className="grid flex-1 grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left: 3D Spatial Twin + Active Contagion Vectors */}
        <section className="flex flex-col gap-3 lg:col-span-7 xl:col-span-8">
          <div className="h-[480px] w-full lg:h-[580px]">
            <SpatialTwin3D
              graph={graph}
              contagion={contagion}
              selectedNodeId={selectedNodeId}
              onSelectNode={setSelectedNodeId}
              focusStressedOnly={focusStressedOnly}
              showSatelliteBbox={showSatelliteBbox}
            />
          </div>

          {/* Active Mycorrhizal Contagion Vectors */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
            <div className="mb-2 flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-slate-300">
              <span>Active Mycorrhizal Contagion Vectors</span>
              <span className="font-mono text-slate-400">
                Stressed Nodes: {contagion?.stressed_node_ids.length ?? 0}
              </span>
            </div>
            {contagion && contagion.active_vectors.length > 0 ? (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 md:grid-cols-3">
                {contagion.active_vectors.map((vec) => (
                  <div
                    key={vec.edge_id}
                    className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs"
                  >
                    <span className="font-mono text-cyan-300">
                      {vec.source} → {vec.target}
                    </span>
                    <span className="font-mono font-semibold text-rose-400">
                      {(vec.risk_transfer * 100).toFixed(0)}%
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-xs text-slate-500">
                No active mycorrhizal stress propagation above threshold.
              </div>
            )}
          </div>
        </section>

        {/* Right: Node Telemetry, DSP, Edge ML & Stress Injector */}
        <aside className="lg:col-span-5 xl:col-span-4">
          <NodeInspector
            detail={nodeDetail}
            liveWaveform={activeWaveform}
            onInjectStress={actions.inject}
          />
        </aside>
      </div>

      <RemediationPanel
        plan={remediationPlan}
        resilience={resilience}
        latestReport={latestReport}
        onDispatchAll={() => actions.dispatchRemediation()}
        onLoadReport={actions.loadReport}
      />
    </main>
  );
}
