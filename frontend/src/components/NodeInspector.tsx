"use client";

import React, { useState } from "react";
import { Activity, AlertTriangle, Cpu, Droplets, Radio, Wind } from "lucide-react";
import type {
  NodeDetailResponse,
  StressInjectionRequest,
  StressKind,
  WaveformPoint,
} from "@/lib/types";
import { WaveformChart } from "./WaveformChart";

interface NodeInspectorProps {
  detail: NodeDetailResponse | null;
  liveWaveform: WaveformPoint[];
  onInjectStress: (req: StressInjectionRequest) => Promise<void>;
}

const STRESS_OPTIONS: StressKind[] = ["healthy", "drought", "pathogen", "toxin", "thermal"];

export function NodeInspector({
  detail,
  liveWaveform,
  onInjectStress,
}: NodeInspectorProps) {
  const [injectKind, setInjectKind] = useState<StressKind>("pathogen");
  const [severity, setSeverity] = useState(0.85);
  const [injecting, setInjecting] = useState(false);

  if (!detail) {
    return (
      <div className="flex h-full items-center justify-center rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-400">
        Select a bio-node in the 3D Spatial Twin to inspect DSP, Edge ML, and satellite telemetry.
      </div>
    );
  }

  const gs = detail.graph_state;
  const pred = detail.latest_prediction;
  const fused = detail.latest_fused;
  const feats = detail.latest_features?.features ?? {};
  const waveform = liveWaveform.length > 0 ? liveWaveform : detail.recent_waveform;

  const handleInject = async () => {
    setInjecting(true);
    try {
      await onInjectStress({
        node_id: detail.node_id,
        kind: injectKind,
        severity,
        onset_sec: 0,
      });
    } finally {
      setInjecting(false);
    }
  };

  return (
    <div className="flex h-full flex-col gap-3 overflow-y-auto rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      {/* Header */}
      <div className="flex items-start justify-between border-b border-slate-800 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-bold text-slate-100">{detail.node_id}</h2>
            {gs.is_mother_tree && (
              <span className="rounded bg-cyan-500/20 px-2 py-0.5 text-[10px] font-semibold text-cyan-300">
                ★ MOTHER HUB
              </span>
            )}
          </div>
          <p className="text-xs italic text-slate-400">{gs.species}</p>
        </div>
        <div className="text-right">
          <span className="rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs font-bold uppercase text-amber-300">
            {gs.predicted_stress}
          </span>
          <div className="mt-1 text-[11px] text-slate-400">
            Conf: {((pred?.confidence ?? gs.confidence) * 100).toFixed(1)}%
          </div>
        </div>
      </div>

      {/* Key Scores */}
      <div className="grid grid-cols-3 gap-2">
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
          <div className="text-[10px] uppercase text-slate-400">Early Warning</div>
          <div className="mt-0.5 font-mono text-lg font-bold text-amber-400">
            {(gs.early_warning_score * 100).toFixed(0)}%
          </div>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
          <div className="text-[10px] uppercase text-slate-400">Contagion Risk</div>
          <div className="mt-0.5 font-mono text-lg font-bold text-rose-400">
            {(gs.contagion_risk * 100).toFixed(0)}%
          </div>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
          <div className="flex items-center gap-1 text-[10px] uppercase text-slate-400">
            <AlertTriangle className="h-3 w-3 text-yellow-400" />
            OOD Score
          </div>
          <div className="mt-0.5 font-mono text-lg font-bold text-cyan-300">
            {gs.anomaly_score.toFixed(2)}
          </div>
        </div>
      </div>

      {/* Live Waveform */}
      <WaveformChart points={waveform} nodeId={detail.node_id} />

      {/* Multi-modal Physiological + Satellite */}
      <div className="grid grid-cols-2 gap-2 text-xs">
        <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/50 px-3 py-2">
          <span className="flex items-center gap-1.5 text-slate-400">
            <Droplets className="h-3.5 w-3.5 text-sky-400" /> Sap Flow
          </span>
          <span className="font-mono text-slate-200">{gs.sap_flow_cm_hr.toFixed(1)} cm/h</span>
        </div>
        <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/50 px-3 py-2">
          <span className="flex items-center gap-1.5 text-slate-400">
            <Activity className="h-3.5 w-3.5 text-emerald-400" /> Impedance
          </span>
          <span className="font-mono text-slate-200">{gs.impedance_kohm.toFixed(1)} kΩ</span>
        </div>
        <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/50 px-3 py-2">
          <span className="flex items-center gap-1.5 text-slate-400">
            <Wind className="h-3.5 w-3.5 text-rose-400" /> VOC Flux
          </span>
          <span className="font-mono text-slate-200">{gs.voc_ppb.toFixed(1)} ppb</span>
        </div>
        <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/50 px-3 py-2">
          <span className="flex items-center gap-1.5 text-slate-400">
            <Radio className="h-3.5 w-3.5 text-teal-400" /> Sentinel NDVI
          </span>
          <span className="font-mono text-slate-200">
            {(fused?.ndvi ?? gs.ndvi).toFixed(3)}
          </span>
        </div>
      </div>

      {/* DSP / Wavelet / Spectral Readouts */}
      <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
        <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-300">
          <Cpu className="h-3.5 w-3.5 text-cyan-400" />
          DSP, Wavelet & Spectral Features
        </div>
        <div className="grid grid-cols-2 gap-x-4 gap-y-1 font-mono text-[11px] text-slate-300">
          <div>AP Spike Rate: {(feats.ap_spike_rate_per_min ?? gs.spike_rate_per_min).toFixed(1)}/m</div>
          <div>Dom. Freq: {(feats.dominant_freq_hz ?? 0).toFixed(2)} Hz</div>
          <div>Spec Entropy: {(feats.spectral_entropy ?? 0).toFixed(3)}</div>
          <div>DWT L1 Energy: {(feats.dwt_detail_l1_energy ?? 0).toFixed(2)}</div>
          <div>Bio-Sat Div: {gs.bio_satellite_divergence.toFixed(3)}</div>
          <div>LST: {(fused?.lst_celsius ?? 18.0).toFixed(1)} °C</div>
        </div>
      </div>

      {/* Stress Scenario Injector */}
      <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-3">
        <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-300">
          Inject Stress Scenario → {detail.node_id}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={injectKind}
            onChange={(e) => setInjectKind(e.target.value as StressKind)}
            className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-200"
          >
            {STRESS_OPTIONS.map((opt) => (
              <option key={opt} value={opt}>
                {opt.toUpperCase()}
              </option>
            ))}
          </select>
          <input
            type="range"
            min={0.2}
            max={1.0}
            step={0.05}
            value={severity}
            onChange={(e) => setSeverity(parseFloat(e.target.value))}
            className="w-24 accent-cyan-400"
          />
          <span className="font-mono text-xs text-slate-400">{(severity * 100).toFixed(0)}%</span>
          <button
            onClick={handleInject}
            disabled={injecting}
            className="ml-auto rounded bg-cyan-500 px-3 py-1 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
          >
            {injecting ? "Injecting..." : "Inject"}
          </button>
        </div>
      </div>
    </div>
  );
}
