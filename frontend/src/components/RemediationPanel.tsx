"use client";

import React, { useState } from "react";
import { FileText, Leaf, Send, ShieldCheck } from "lucide-react";
import type {
  CarbonBiodiversityMetrics,
  DiagnosticReport,
  DispatchRoutePlan,
} from "@/lib/types";

interface RemediationPanelProps {
  plan: DispatchRoutePlan | null;
  resilience: CarbonBiodiversityMetrics | null;
  latestReport: DiagnosticReport | null;
  onDispatchAll: () => Promise<void>;
  onLoadReport: () => Promise<DiagnosticReport>;
}

export function RemediationPanel({
  plan,
  resilience,
  latestReport,
  onDispatchAll,
  onLoadReport,
}: RemediationPanelProps) {
  const [dispatching, setDispatching] = useState(false);
  const [showReport, setShowReport] = useState(false);

  const handleDispatch = async () => {
    setDispatching(true);
    try {
      await onDispatchAll();
    } finally {
      setDispatching(false);
    }
  };

  const handleOpenReport = async () => {
    await onLoadReport();
    setShowReport((v) => !v);
  };

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/65 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-emerald-400" />
          <div>
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-100">
              Autonomous Remediation & Natural Capital Ledger
            </h2>
            <p className="text-xs text-slate-400">
              Priority route:{" "}
              <span className="font-mono text-cyan-300">
                {plan && plan.route_node_order.length > 0
                  ? plan.route_node_order.join(" → ")
                  : "All nodes nominal"}
              </span>
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={handleDispatch}
            disabled={dispatching || !plan || plan.actions.length === 0}
            className="flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-40"
          >
            <Send className="h-3.5 w-3.5" />
            {dispatching ? "Dispatching..." : "Dispatch Autonomous Route"}
          </button>

          <button
            onClick={handleOpenReport}
            className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
          >
            <FileText className="h-3.5 w-3.5 text-cyan-400" />
            {showReport ? "Hide Report" : "Diagnostic Report"}
          </button>
        </div>
      </div>

      {/* Carbon & Biodiversity Metrics */}
      {resilience && (
        <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
            <div className="text-[10px] uppercase text-slate-400">Biodiversity Index</div>
            <div className="mt-0.5 font-mono text-base font-bold text-emerald-400">
              {(resilience.biodiversity_resilience_index * 100).toFixed(1)}%
            </div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
            <div className="flex items-center gap-1 text-[10px] uppercase text-slate-400">
              <Leaf className="h-3 w-3 text-emerald-400" /> Avoided Carbon
            </div>
            <div className="mt-0.5 font-mono text-base font-bold text-cyan-300">
              {resilience.estimated_avoided_carbon_loss_kg_co2e.toFixed(0)} kg CO₂e
            </div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
            <div className="text-[10px] uppercase text-slate-400">Mother Preservation</div>
            <div className="mt-0.5 font-mono text-base font-bold text-sky-300">
              {(resilience.mother_tree_preservation_score * 100).toFixed(0)}%
            </div>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
            <div className="text-[10px] uppercase text-slate-400">Intervention ROI</div>
            <div className="mt-0.5 font-mono text-base font-bold text-amber-300">
              {resilience.intervention_roi_kg_co2e_per_usd.toFixed(1)} kg/$
            </div>
          </div>
        </div>
      )}

      {/* Action Queue */}
      {plan && plan.actions.length > 0 && (
        <div className="mt-3 grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
          {plan.actions.map((act) => (
            <div
              key={act.action_id}
              className="flex flex-col justify-between rounded-lg border border-slate-800 bg-slate-950/75 p-3 text-xs"
            >
              <div className="flex items-center justify-between">
                <span className="font-mono font-bold text-cyan-300">
                  {act.node_id} {act.is_mother_tree_hub ? "★" : ""}
                </span>
                <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] uppercase text-amber-300">
                  {act.status}
                </span>
              </div>
              <div className="mt-1 font-medium text-slate-200">{act.description}</div>
              <div className="mt-2 flex items-center justify-between font-mono text-[11px] text-slate-400">
                <span>Prio: {act.priority_score.toFixed(2)}</span>
                <span>-${act.estimated_cost_usd.toFixed(0)}</span>
                <span>Lead: {act.containment_lead_time_min.toFixed(0)}m</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Diagnostic Markdown Report Drawer */}
      {showReport && latestReport && (
        <div className="mt-3 rounded-lg border border-cyan-500/30 bg-slate-950 p-3">
          <div className="mb-1 text-xs font-semibold text-cyan-300">
            {latestReport.report_id} — {latestReport.executive_summary}
          </div>
          <pre className="max-h-52 overflow-auto whitespace-pre-wrap font-mono text-[11px] text-slate-300">
            {latestReport.markdown_body}
          </pre>
        </div>
      )}
    </section>
  );
}
