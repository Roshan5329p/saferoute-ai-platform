import { AlertCircle, CloudRain, Gauge, Info, ShieldAlert, X } from 'lucide-react';
import type { SegmentProfile } from '../types/api';
import { RiskBadge } from './RiskBadge';

export function SegmentProfileDrawer({
  profile,
  loading,
  cachedAt,
  onClose,
}: {
  profile: SegmentProfile | null;
  loading: boolean;
  cachedAt?: string | null;
  onClose: () => void;
}) {
  if (!profile && !loading) return null;

  return (
    <aside className="fixed right-0 top-16 bottom-0 z-30 w-full max-w-[440px] overflow-y-auto border-l border-[#102F36]/15 bg-[#F4F3E9] shadow-2xl">
      <div className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-[#102F36]/10 bg-[#102F36] p-4 text-[#F4F3E9]">
        <div className="min-w-0">
          <div className="font-[JetBrains_Mono] text-[11px] uppercase tracking-wider text-[#E6FF58]">
            {profile?.segment_id ?? 'Loading segment...'}
          </div>
          <h3 className="mt-0.5 truncate text-lg font-bold">{profile?.road_name ?? 'Road Segment Profile'}</h3>
          {cachedAt && (
            <p className="mt-1 text-[11px] text-amber-300">
              Cached snapshot · Last updated {new Date(cachedAt).toLocaleString()}
            </p>
          )}
        </div>
        <button
          onClick={onClose}
          className="rounded-lg bg-white/10 p-1.5 text-[#D8EFF0] hover:bg-white/20"
          aria-label="Close segment profile"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {loading && (
        <div className="space-y-4 p-5">
          <div className="h-20 animate-pulse rounded-xl bg-[#102F36]/10" />
          <div className="h-32 animate-pulse rounded-xl bg-[#102F36]/10" />
          <div className="h-28 animate-pulse rounded-xl bg-[#102F36]/10" />
        </div>
      )}

      {!loading && profile && (
        <div className="space-y-4 p-4 text-sm">
          {/* Summary header */}
          <div className="rounded-2xl border border-[#102F36]/10 bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <RiskBadge category={profile.final_risk_category} />
              <span className="font-[JetBrains_Mono] text-xs font-medium text-[#102F36]/70">
                Confidence: <strong className="uppercase">{profile.confidence_level}</strong>
              </span>
            </div>
            <div className="mt-3 grid grid-cols-3 gap-2 text-center">
              <div className="rounded-xl bg-[#D8EFF0]/60 p-2">
                <div className="text-[10px] uppercase text-[#102F36]/70">Road Class</div>
                <div className="font-semibold capitalize">{profile.highway_class}</div>
              </div>
              <div className="rounded-xl bg-[#D8EFF0]/60 p-2">
                <div className="text-[10px] uppercase text-[#102F36]/70">Vehicle</div>
                <div className="font-semibold capitalize">{profile.vehicle_category.replace('_', ' ')}</div>
              </div>
              <div className="rounded-xl bg-[#D8EFF0]/60 p-2">
                <div className="text-[10px] uppercase text-[#102F36]/70">Data Complete</div>
                <div className="font-[JetBrains_Mono] font-semibold">
                  {Math.round(profile.data_completeness_score * 100)}%
                </div>
              </div>
            </div>
            {!profile.vehicle_suitable && (
              <div className="mt-3 flex items-start gap-2 rounded-xl border border-red-300 bg-red-50 p-2.5 text-xs text-red-800">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{profile.prohibition_reason}</span>
              </div>
            )}
          </div>

          {/* Cautious Speed Advisory */}
          <div className="rounded-2xl border border-[#102F36]/10 bg-[#102F36] p-4 text-[#F4F3E9]">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#E6FF58]">
                <Gauge className="h-4 w-4" /> Cautious Speed Advisory
              </span>
              {profile.speed_advisory.recommended_max_kph ? (
                <span className="rounded-lg bg-[#E6FF58] px-2.5 py-0.5 font-[JetBrains_Mono] text-sm font-bold text-[#102F36]">
                  ≤ {profile.speed_advisory.recommended_max_kph} km/h
                </span>
              ) : (
                <span className="text-xs text-[#D8EFF0]">No special cap</span>
              )}
            </div>
            <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-[#D8EFF0]">
              {profile.speed_advisory.factors.map((f, i) => (
                <li key={i}>{f}</li>
              ))}
            </ul>
            <p className="mt-2 text-[10px] text-[#D8EFF0]/70">{profile.speed_advisory.disclaimer}</p>
          </div>

          {/* Layer 1: ML Calibrated Historical Severity Prior + SHAP */}
          <div className="rounded-2xl border border-[#102F36]/10 bg-white p-4">
            <div className="flex items-center justify-between gap-2">
              <h4 className="font-bold">1. ML Severity Prior (Calibrated)</h4>
              <span className="font-[JetBrains_Mono] text-[10px] text-[#102F36]/60">
                {profile.ml_prediction.model_version}
              </span>
            </div>
            {profile.ml_prediction.domain_shift_warning && (
              <div className="mt-2 flex items-start gap-1.5 rounded-lg border border-amber-300 bg-amber-50 p-2 text-[11px] text-amber-800">
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{profile.ml_prediction.domain_shift_reason}</span>
              </div>
            )}
            {profile.ml_prediction.insufficient_data ? (
              <p className="mt-2 rounded-lg bg-slate-100 p-2.5 text-xs text-slate-700">
                Insufficient pre-incident features for ML inference — segment is flagged <strong>Unknown</strong>, never
                Low Risk.
              </p>
            ) : (
              <>
                <div className="mt-2 flex items-baseline justify-between">
                  <span className="text-xs text-[#102F36]/70">
                    P(Fatal / Grievous | crash occurs)
                  </span>
                  <span className="font-[JetBrains_Mono] text-xl font-bold text-[#102F36]">
                    {((profile.ml_prediction.ml_severity_probability ?? 0) * 100).toFixed(1)}%
                  </span>
                </div>
                {profile.ml_prediction.shap_explanations.length > 0 && (
                  <div className="mt-3 space-y-2">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-[#102F36]/60">
                      SHAP Feature Contributions
                    </div>
                    {profile.ml_prediction.shap_explanations.map((s) => (
                      <div key={s.feature} className="rounded-lg bg-[#F4F3E9] p-2 text-xs">
                        <div className="flex items-center justify-between font-medium">
                          <span>{s.display_name}</span>
                          <span
                            className={`font-[JetBrains_Mono] font-semibold ${
                              s.direction === 'increases_severity_risk' ? 'text-red-700' : 'text-green-700'
                            }`}
                          >
                            {s.shap_value >= 0 ? '+' : ''}
                            {s.shap_value.toFixed(3)}
                          </span>
                        </div>
                        <div className="text-[11px] text-[#102F36]/70">{s.raw_value}</div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
            <p className="mt-2 flex items-start gap-1 text-[10px] text-[#102F36]/60">
              <Info className="mt-0.5 h-3 w-3 shrink-0" />
              <span>{profile.ml_prediction.limitations_note}</span>
            </p>
          </div>

          {/* Layer 2: Rule-based Adjustments */}
          <div className="rounded-2xl border border-[#102F36]/10 bg-white p-4">
            <h4 className="font-bold">2. Rule-Based Context Adjustments</h4>
            {profile.rule_adjustments.length === 0 ? (
              <p className="mt-1.5 text-xs text-[#102F36]/65">No extra geometry, weather, or hazard penalties applied.</p>
            ) : (
              <ul className="mt-2 space-y-1.5">
                {profile.rule_adjustments.map((r, i) => (
                  <li key={i} className="flex items-start justify-between gap-2 rounded-lg bg-[#F4F3E9] p-2 text-xs">
                    <div>
                      <div className="font-medium">{r.reason}</div>
                      <div className="font-[JetBrains_Mono] text-[10px] text-[#102F36]/55">{r.source}</div>
                    </div>
                    <span className="font-[JetBrains_Mono] font-semibold text-amber-800">+{r.impact.toFixed(2)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Layer 3: Verified vs Unverified Hazards */}
          <div className="rounded-2xl border border-[#102F36]/10 bg-white p-4">
            <h4 className="font-bold">3. Community Hazards</h4>
            <div className="mt-2 space-y-2">
              <div className="text-[11px] font-semibold text-green-800">
                Verified Hazards ({profile.verified_hazards.length})
              </div>
              {profile.verified_hazards.length === 0 ? (
                <p className="text-xs text-[#102F36]/60">None verified on this segment.</p>
              ) : (
                profile.verified_hazards.map((h) => (
                  <div key={h.id} className="rounded-lg border border-red-200 bg-red-50/60 p-2 text-xs">
                    <div className="font-semibold capitalize">
                      {h.category.replace('_', ' ')} · {h.severity_hint}
                    </div>
                    <p className="text-[#102F36]/80">{h.description}</p>
                  </div>
                ))
              )}

              <div className="pt-2 text-[11px] font-semibold text-amber-800">
                Unverified Pending Reports ({profile.unverified_reports.length})
              </div>
              {profile.unverified_reports.length === 0 ? (
                <p className="text-xs text-[#102F36]/60">No unverified reports.</p>
              ) : (
                profile.unverified_reports.map((h) => (
                  <div key={h.id} className="rounded-lg border border-dashed border-amber-400 bg-amber-50/60 p-2 text-xs">
                    <div className="font-semibold capitalize">
                      {h.category.replace('_', ' ')} (Unverified)
                    </div>
                    <p className="text-[#102F36]/80">{h.description}</p>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Weather & Traffic */}
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-2xl border border-[#102F36]/10 bg-[#D8EFF0]/50 p-3 text-xs">
              <div className="flex items-center gap-1 font-semibold">
                <CloudRain className="h-3.5 w-3.5" /> Live Weather
              </div>
              {profile.weather_context.status === 'available' ? (
                <div className="mt-1 space-y-0.5 font-[JetBrains_Mono] text-[11px]">
                  <div>Temp: {profile.weather_context.temp_c ?? '—'}°C</div>
                  <div>Rain: {profile.weather_context.rain_mm ?? 0} mm</div>
                  <div>Wind: {profile.weather_context.wind_kph ?? '—'} km/h</div>
                </div>
              ) : (
                <p className="mt-1 text-[11px] text-[#102F36]/70">Unavailable</p>
              )}
            </div>
            <div className="rounded-2xl border border-[#102F36]/10 bg-[#D8EFF0]/50 p-3 text-xs">
              <div className="font-semibold">Live Traffic</div>
              {profile.traffic_context.status === 'available' ? (
                <div className="mt-1 space-y-0.5 font-[JetBrains_Mono] text-[11px]">
                  <div>Now: {profile.traffic_context.current_speed_kph} km/h</div>
                  <div>Free: {profile.traffic_context.free_flow_speed_kph} km/h</div>
                </div>
              ) : (
                <p className="mt-1 text-[11px] text-[#102F36]/70">
                  Unavailable (key not configured)
                </p>
              )}
            </div>
          </div>

          {/* Precautions & Sources */}
          <div className="rounded-2xl border border-[#102F36]/10 bg-white p-4 text-xs">
            <h4 className="font-bold">Recommended Precautions</h4>
            <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[#102F36]/80">
              {profile.precautions.map((p, i) => (
                <li key={i}>{p}</li>
              ))}
            </ul>
            <div className="mt-3 border-t border-[#102F36]/10 pt-2 font-[JetBrains_Mono] text-[10px] text-[#102F36]/60">
              <div>Geometry: {profile.sources.geometry}</div>
              <div>Updated: {new Date(profile.last_updated).toLocaleString()}</div>
            </div>
          </div>
        </div>
      )}
    </aside>
  );
}
