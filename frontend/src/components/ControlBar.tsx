"use client";

import React from "react";
import { Pause, Play, RotateCcw, SkipForward, Sprout } from "lucide-react";
import type { ConnectionMode } from "@/hooks/useAuraTelemetry";

interface ControlBarProps {
  networkName: string;
  connectionMode: ConnectionMode;
  stepIndex: number;
  totalSteps: number;
  elapsedSec: number;
  isPlaying: boolean;
  resilienceIndex: number;
  focusStressedOnly: boolean;
  showSatelliteBbox: boolean;
  onTogglePlayPause: () => void;
  onStep: () => void;
  onReset: () => void;
  onToggleFocusStressed: () => void;
  onToggleSatelliteBbox: () => void;
}

export function ControlBar({
  networkName,
  connectionMode,
  stepIndex,
  totalSteps,
  elapsedSec,
  isPlaying,
  resilienceIndex,
  focusStressedOnly,
  showSatelliteBbox,
  onTogglePlayPause,
  onStep,
  onReset,
  onToggleFocusStressed,
  onToggleSatelliteBbox,
}: ControlBarProps) {
  const badgeColor =
    connectionMode === "websocket"
      ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/40"
      : connectionMode === "rest-fallback"
      ? "bg-amber-500/20 text-amber-300 border-amber-500/40"
      : "bg-rose-500/20 text-rose-300 border-rose-500/40";

  return (
    <header className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/75 px-4 py-3 backdrop-blur">
      <div className="flex items-center gap-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-cyan-500/15 text-cyan-400">
          <Sprout className="h-5 w-5" />
        </div>
        <div>
          <h1 className="text-sm font-bold tracking-wide text-slate-100 sm:text-base">
            AURA: Cognitive Bio-Synchronous Climate Network
          </h1>
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <span>{networkName}</span>
            <span>•</span>
            <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase ${badgeColor}`}>
              {connectionMode}
            </span>
          </div>
        </div>
      </div>

      {/* Resilience & Playback Controls */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="mr-2 rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-1.5 text-xs">
          <span className="text-slate-400">Resilience: </span>
          <span className="font-mono font-bold text-emerald-400">
            {(resilienceIndex * 100).toFixed(1)}%
          </span>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-1.5 font-mono text-xs text-slate-300">
          Step {stepIndex + 1}/{Math.max(1, totalSteps)} • {elapsedSec.toFixed(0)}s
        </div>

        <button
          onClick={onTogglePlayPause}
          className="flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-100 hover:bg-slate-700"
        >
          {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
          {isPlaying ? "Pause" : "Play"}
        </button>

        <button
          onClick={onStep}
          className="flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-100 hover:bg-slate-700"
        >
          <SkipForward className="h-3.5 w-3.5" />
          Step
        </button>

        <button
          onClick={onReset}
          className="flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-100 hover:bg-slate-700"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Reset
        </button>

        <button
          onClick={onToggleFocusStressed}
          className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
            focusStressedOnly
              ? "border-rose-500/60 bg-rose-500/20 text-rose-300"
              : "border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700"
          }`}
        >
          Stressed Subgraph
        </button>

        <button
          onClick={onToggleSatelliteBbox}
          className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
            showSatelliteBbox
              ? "border-cyan-500/60 bg-cyan-500/20 text-cyan-300"
              : "border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700"
          }`}
        >
          Sentinel BBox
        </button>
      </div>
    </header>
  );
}
