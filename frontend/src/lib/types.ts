export type StressKind = "healthy" | "drought" | "pathogen" | "toxin" | "thermal";

export interface GraphNodeState {
  node_id: string;
  species: string;
  biome: string;
  latitude: number;
  longitude: number;
  elevation_m: number;
  in_satellite_bbox: boolean;
  predicted_stress: StressKind;
  confidence: number;
  early_warning_score: number;
  bio_satellite_divergence: number;
  anomaly_score: number;
  is_ood_anomaly: boolean;
  contagion_risk: number;
  centrality_score: number;
  is_mother_tree: boolean;
  mean_bio_potential_mv: number;
  spike_rate_per_min: number;
  sap_flow_cm_hr: number;
  impedance_kohm: number;
  voc_ppb: number;
  ndvi: number;
}

export interface GraphEdge {
  edge_id: string;
  source: string;
  target: string;
  kind: "mycorrhizal" | "spatial_proximity";
  length_m: number;
  conductivity: number;
  propagation_delay_sec: number;
  attenuation: number;
}

export interface SpatialBioGraph {
  network_name: string;
  region_name: string;
  biome: string;
  satellite_bbox: [number, number, number, number];
  nodes: Record<string, GraphNodeState>;
  edges: GraphEdge[];
}

export interface ContagionVector {
  edge_id: string;
  source: string;
  target: string;
  edge_kind: string;
  risk_transfer: number;
  propagation_delay_sec: number;
}

export interface ContagionReport {
  stressed_node_ids: string[];
  highest_risk_node_id: string | null;
  network_resilience_index: number;
  active_vectors: ContagionVector[];
}

export interface WaveformPoint {
  elapsed_sec: number;
  bio_potential_mv: number;
  raw_adc_mv: number;
  action_potential_spike: boolean;
}

export interface TelemetryStreamFrame {
  timestamp: string;
  step_index: number;
  total_steps: number;
  elapsed_sec: number;
  graph: SpatialBioGraph;
  contagion: ContagionReport;
  latest_waveforms: Record<string, WaveformPoint[]>;
  resilience?: CarbonBiodiversityMetrics | null;
  remediation_plan?: DispatchRoutePlan | null;
}

export type ActuatorStatus = "pending" | "dispatched" | "active" | "completed" | "aborted";

export interface RemediationAction {
  action_id: string;
  node_id: string;
  stress_kind: StressKind;
  protocol: string;
  description: string;
  priority_score: number;
  status: ActuatorStatus;
  estimated_cost_usd: number;
  expected_stress_reduction: number;
  containment_lead_time_min: number;
  ticks_remaining: number;
  is_mother_tree_hub: boolean;
}

export interface DispatchRoutePlan {
  generated_at: string;
  network_name: string;
  route_node_order: string[];
  actions: RemediationAction[];
  total_estimated_cost_usd: number;
  mean_expected_stress_reduction: number;
  estimated_total_lead_time_min: number;
}

export interface CarbonBiodiversityMetrics {
  timestamp: string;
  network_name: string;
  biodiversity_resilience_index: number;
  mycorrhizal_connectivity_score: number;
  mother_tree_preservation_score: number;
  contagion_containment_score: number;
  estimated_avoided_carbon_loss_kg_co2e: number;
  estimated_avoided_carbon_loss_tco2e: number;
  active_interventions: number;
  completed_interventions: number;
  intervention_roi_kg_co2e_per_usd: number;
}

export interface DiagnosticReport {
  report_id: string;
  generated_at: string;
  network_name: string;
  region_name: string;
  resilience_metrics: CarbonBiodiversityMetrics;
  dispatch_plan: DispatchRoutePlan;
  executive_summary: string;
  markdown_body: string;
}

export interface FusedTelemetryFrame {
  window_start: string;
  window_end: string;
  elapsed_sec: number;
  node_id: string;
  species: string;
  mean_bio_potential_mv: number;
  peak_to_peak_mv: number;
  spike_count: number;
  spike_rate_per_min: number;
  mean_sap_flow_cm_hr: number;
  mean_impedance_kohm: number;
  mean_voc_ppb: number;
  ndvi: number;
  ndwi: number;
  lst_celsius: number;
  vpd_kpa: number;
  soil_moisture_m3_m3: number;
  bio_satellite_divergence: number;
  early_warning_score: number;
  predicted_regime: StressKind;
}

export interface EdgePrediction {
  node_id: string;
  elapsed_sec: number;
  ground_truth_stress: StressKind;
  predicted_stress: StressKind;
  confidence: number;
  pre_visual_stress_prob: number;
  class_probabilities: Record<string, number>;
  anomaly_score: number;
  is_ood_anomaly: boolean;
}

export interface BioFeatureWindow {
  node_id: string;
  elapsed_sec: number;
  ground_truth_stress: StressKind;
  stress_intensity: number;
  features: Record<string, number>;
}

export interface NodeDetailResponse {
  node_id: string;
  graph_state: GraphNodeState;
  latest_fused: FusedTelemetryFrame | null;
  latest_prediction: EdgePrediction | null;
  latest_features: BioFeatureWindow | null;
  recent_waveform: WaveformPoint[];
}

export interface SimulationStatus {
  network_name: string;
  current_step: number;
  total_steps: number;
  elapsed_sec: number;
  is_playing: boolean;
  playback_speed: number;
  contagion: ContagionReport;
}

export interface StressInjectionRequest {
  node_id: string;
  kind: StressKind;
  severity: number;
  onset_sec: number;
}
