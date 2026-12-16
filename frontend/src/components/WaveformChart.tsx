"use client";

import React from "react";
import type { WaveformPoint } from "@/lib/types";

interface WaveformChartProps {
  points: WaveformPoint[];
  nodeId: string;
}

export function WaveformChart({ points, nodeId }: WaveformChartProps) {
  if (!points || points.length < 2) {
    return (
      <div className="flex h-36 items-center justify-center rounded-lg border border-slate-800 bg-slate-950/60 text-xs text-slate-500">
        Waiting for bio-potential stream ({nodeId})...
      </div>
    );
  }

  const width = 520;
  const height = 135;
  const padX = 10;
  const padY = 14;

  const vals = points.map((p) => p.bio_potential_mv);
  const rawVals = points.map((p) => p.raw_adc_mv);
  const minV = Math.min(...vals, ...rawVals) - 2;
  const maxV = Math.max(...vals, ...rawVals) + 2;
  const spanV = Math.max(1e-3, maxV - minV);

  const toX = (idx: number) =>
    padX + (idx / (points.length - 1)) * (width - 2 * padX);
  const toY = (v: number) =>
    height - padY - ((v - minV) / spanV) * (height - 2 * padY);

  const rawPath = points
    .map((p, i) => `${i === 0 ? "M" : "L"}${toX(i).toFixed(1)},${toY(p.raw_adc_mv).toFixed(1)}`)
    .join(" ");
  const bioPath = points
    .map((p, i) => `${i === 0 ? "M" : "L"}${toX(i).toFixed(1)},${toY(p.bio_potential_mv).toFixed(1)}`)
    .join(" ");

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
      <div className="mb-1 flex items-center justify-between text-[11px] text-slate-400">
        <span>Phytovoltage Waveform ({nodeId})</span>
        <span className="font-mono text-cyan-300">
          [{minV.toFixed(1)} .. {maxV.toFixed(1)} mV]
        </span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="h-32 w-full">
        <path d={rawPath} fill="none" stroke="#334155" strokeWidth="1" />
        <path d={bioPath} fill="none" stroke="#38bdf8" strokeWidth="1.8" />
        {points.map((p, i) =>
          p.action_potential_spike ? (
            <circle
              key={i}
              cx={toX(i)}
              cy={toY(p.bio_potential_mv)}
              r="3"
              fill="#f43f5e"
            />
          ) : null
        )}
      </svg>
    </div>
  );
}
