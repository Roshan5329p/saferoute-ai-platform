export type VehicleCategory = 'two_wheeler' | 'car' | 'heavy_vehicle';
export type RiskCategory = 'low' | 'medium' | 'high' | 'unknown';

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: 'user' | 'authority' | 'admin';
  is_active: boolean;
  created_at?: string;
}

export interface VehicleRecord {
  id: string;
  category: VehicleCategory;
  label: string;
  height_m: number | null;
  weight_tons: number | null;
  is_default: boolean;
}

export interface ShapContribution {
  feature: string;
  display_name: string;
  raw_value: string;
  shap_value: number;
  direction: 'increases_severity_risk' | 'decreases_severity_risk';
  explanation: string;
}

export interface MLPrediction {
  model_version: string;
  predicted_at: string;
  prediction_role: string;
  insufficient_data: boolean;
  domain_shift_warning: boolean;
  domain_shift_reason?: string | null;
  risk_category: RiskCategory;
  ml_severity_probability: number | null;
  confidence_level: 'high' | 'medium' | 'low' | 'insufficient';
  shap_explanations: ShapContribution[];
  thresholds_used?: Record<string, number> | null;
  limitations_note: string;
}

export interface HazardItem {
  id: string;
  category: string;
  severity_hint: 'low' | 'medium' | 'high';
  description: string;
  status: 'pending' | 'verified' | 'rejected' | 'resolved' | 'expired';
  lat: number;
  lon: number;
  reported_at?: string | null;
  is_verified: boolean;
  segment_id?: string | null;
  reporter_name?: string | null;
  road_name?: string | null;
  duplicate_of_id?: string | null;
}

export interface WeatherContext {
  status: 'available' | 'unavailable';
  provider: string;
  cached?: boolean;
  temp_c?: number | null;
  rain_mm?: number | null;
  visibility_m?: number | null;
  wind_kph?: number | null;
  weather_code?: number | null;
  is_day?: boolean | null;
  observed_at?: string;
  reason?: string;
  attribution?: string;
}

export interface TrafficContext {
  status: 'available' | 'unavailable';
  provider: string;
  current_speed_kph?: number | null;
  free_flow_speed_kph?: number | null;
  congestion_ratio?: number | null;
  confidence?: number | null;
  observed_at?: string;
  reason?: string;
}

export interface SegmentProfile {
  segment_id: string;
  road_name: string;
  corridor_tag: string;
  highway_class: string;
  vehicle_category: VehicleCategory;
  vehicle_suitable: boolean;
  prohibition_reason?: string | null;
  final_risk_category: RiskCategory;
  composite_risk_score: number | null;
  confidence_level: 'high' | 'medium' | 'low' | 'insufficient';
  data_completeness_score: number;
  geometry_metrics: {
    length_m: number;
    lanes: number | null;
    width_m: number | null;
    surface: string | null;
    is_divided: boolean | null;
    is_bridge: boolean;
    is_lit: boolean | null;
    maxspeed_kph: number | null;
    hgv_restricted: boolean;
    curvature_deg_per_100m: number | null;
    min_curve_radius_m: number | null;
    junction_density_per_km: number | null;
    historical_crash_context: string | null;
  };
  ml_prediction: MLPrediction;
  rule_adjustments: Array<{
    rule: string;
    source: string;
    impact: number;
    reason: string;
  }>;
  verified_hazards: HazardItem[];
  unverified_reports: HazardItem[];
  weather_context: WeatherContext;
  traffic_context: TrafficContext;
  speed_advisory: {
    recommended_max_kph: number | null;
    is_statutory_limit: boolean;
    disclaimer: string;
    factors: string[];
  };
  precautions: string[];
  sources: Record<string, string | undefined>;
  last_updated: string;
}

export interface SegmentGeoJSON {
  type: 'FeatureCollection';
  vehicle_category: VehicleCategory;
  count: number;
  features: Array<{
    type: 'Feature';
    id: string;
    geometry: { type: 'LineString'; coordinates: number[][] };
    properties: {
      segment_id: string;
      road_name: string;
      corridor_tag: string;
      highway_class: string;
      length_m: number;
      risk_category: RiskCategory;
      composite_risk_score: number | null;
      ml_severity_prob: number | null;
      confidence_level: string;
      data_completeness_score: number;
      vehicle_suitable: boolean;
      verified_hazard_count: number;
      unverified_report_count: number;
      curvature_deg_per_100m: number | null;
      centroid_lat: number;
      centroid_lon: number;
    };
  }>;
}

export interface PlannedRoute {
  route_index: number;
  label: string;
  provider: string;
  distance_m: number;
  distance_km: number;
  duration_s: number;
  duration_min: number;
  geometry: { type: 'LineString'; coordinates: number[][] };
  vehicle_category: VehicleCategory;
  vehicle_suitable: boolean;
  prohibition_reasons: string[];
  peak_segment_risk: RiskCategory;
  exposure_index: number;
  matched_segment_count: number;
  breakdown_m: { low: number; medium: number; high: number; unknown: number };
  data_coverage_pct: number;
  unknown_coverage_pct: number;
  verified_hazard_count: number;
  unverified_report_count: number;
  critical_hotspots: Array<{
    segment_id: string;
    road_name: string;
    risk_category: RiskCategory;
    score: number | null;
    length_m: number;
    lat: number;
    lon: number;
    reason: string;
  }>;
  badge: string;
}

export interface RoutePlanResponse {
  generated_at: string;
  vehicle_category: VehicleCategory;
  provider_note: string;
  weather_context: WeatherContext;
  traffic_context: TrafficContext;
  safety_wording_note: string;
  origin_label: string;
  dest_label: string;
  saved_route_id?: string;
  routes: PlannedRoute[];
}
