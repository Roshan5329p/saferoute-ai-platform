import { Bookmark, Clock, Compass, Navigation2, ShieldAlert } from 'lucide-react';
import maplibregl from 'maplibre-gl';
import { useEffect, useRef, useState } from 'react';
import { apiFetch, MAP_STYLE_URL } from '../api/client';
import { RISK_HEX, RiskBadge } from '../components/RiskBadge';
import { useApp } from '../context/AppContext';
import { offlineDb } from '../db/offlineDb';
import type { RoutePlanResponse } from '../types/api';

interface PlaceOption {
  label: string;
  lat: number;
  lon: number;
}

const PRESETS = [
  {
    id: 'iitm_mahabalipuram',
    label: 'IIT Madras → Mahabalipuram (ECR / OMR)',
    origin: { label: 'IIT Madras, Chennai', lat: 12.9915, lon: 80.2337 },
    dest: { label: 'Mahabalipuram (Mamallapuram)', lat: 12.6208, lon: 80.1945 },
  },
  {
    id: 'guindy_chengalpattu',
    label: 'Guindy → Chengalpattu (GST NH-32)',
    origin: { label: 'Guindy, Chennai', lat: 13.0067, lon: 80.2206 },
    dest: { label: 'Chengalpattu Junction (NH-32)', lat: 12.6819, lon: 79.9765 },
  },
  {
    id: 'chengapally_walayar',
    label: 'Chengapally → Walayar (NH-544 Study Corridor)',
    origin: { label: 'Chengapally (NH-544)', lat: 11.127, lon: 77.454 },
    dest: { label: 'Walayar Checkpost (NH-544)', lat: 10.838, lon: 76.847 },
  },
];

export default function RoutePlannerPage() {
  const { vehicle } = useApp();
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);

  const [originQuery, setOriginQuery] = useState(PRESETS[0].origin.label);
  const [destQuery, setDestQuery] = useState(PRESETS[0].dest.label);
  const [origin, setOrigin] = useState<PlaceOption>(PRESETS[0].origin);
  const [dest, setDest] = useState<PlaceOption>(PRESETS[0].dest);
  const [originResults, setOriginResults] = useState<PlaceOption[]>([]);
  const [destResults, setDestResults] = useState<PlaceOption[]>([]);

  const [plan, setPlan] = useState<RoutePlanResponse | null>(null);
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [savedNotice, setSavedNotice] = useState('');

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: mapContainerRef.current,
      style: MAP_STYLE_URL,
      center: [80.2, 12.82],
      zoom: 10,
      attributionControl: { compact: true },
    });
    map.addControl(new maplibregl.NavigationControl(), 'bottom-right');
    mapRef.current = map;
    map.on('load', () => {
      map.addSource('planned-routes', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] },
      });
      map.addLayer({
        id: 'planned-routes-alt',
        type: 'line',
        source: 'planned-routes',
        filter: ['==', ['get', 'selected'], false],
        paint: { 'line-color': '#64748B', 'line-width': 5, 'line-opacity': 0.6, 'line-dasharray': [2, 1.5] },
      });
      map.addLayer({
        id: 'planned-routes-selected',
        type: 'line',
        source: 'planned-routes',
        filter: ['==', ['get', 'selected'], true],
        paint: { 'line-color': '#102F36', 'line-width': 7 },
      });
      map.addLayer({
        id: 'planned-routes-accent',
        type: 'line',
        source: 'planned-routes',
        filter: ['==', ['get', 'selected'], true],
        paint: { 'line-color': '#E6FF58', 'line-width': 3 },
      });
    });
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !plan) return;
    const fc: GeoJSON.FeatureCollection = {
      type: 'FeatureCollection',
      features: plan.routes.map((r) => ({
        type: 'Feature',
        properties: { idx: r.route_index, selected: r.route_index === selectedIdx },
        geometry: r.geometry as GeoJSON.LineString,
      })),
    };
    const apply = () => {
      const src = map.getSource('planned-routes') as maplibregl.GeoJSONSource | undefined;
      if (src) src.setData(fc);
      const sel = plan.routes[selectedIdx] ?? plan.routes[0];
      if (sel && sel.geometry.coordinates.length > 1) {
        const bounds = new maplibregl.LngLatBounds();
        sel.geometry.coordinates.forEach((c) => bounds.extend([c[0], c[1]]));
        map.fitBounds(bounds, { padding: 60, duration: 700 });
      }
    };
    if (map.isStyleLoaded()) apply();
    else map.once('load', apply);
  }, [plan, selectedIdx]);

  const searchPlace = async (q: string, side: 'origin' | 'dest') => {
    if (side === 'origin') setOriginQuery(q);
    else setDestQuery(q);
    if (q.trim().length < 2) {
      if (side === 'origin') setOriginResults([]);
      else setDestResults([]);
      return;
    }
    try {
      const res = await apiFetch<{ results: PlaceOption[] }>(`/routes/geocode?q=${encodeURIComponent(q)}&limit=5`);
      if (side === 'origin') setOriginResults(res.results);
      else setDestResults(res.results);
    } catch {
      // ignore offline typeahead errors
    }
  };

  const runPlan = async (o = origin, d = dest) => {
    setLoading(true);
    setError('');
    setSavedNotice('');
    try {
      const res = await apiFetch<RoutePlanResponse>('/routes/plan', {
        method: 'POST',
        body: JSON.stringify({
          origin_lat: o.lat,
          origin_lon: o.lon,
          dest_lat: d.lat,
          dest_lon: d.lon,
          origin_label: o.label,
          dest_label: d.label,
          vehicle_category: vehicle,
        }),
      });
      setPlan(res);
      setSelectedIdx(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to plan routes.');
    } finally {
      setLoading(false);
    }
  };

  const saveOffline = async () => {
    if (!plan) return;
    await offlineDb.cachedRoutes.put({
      id: `${origin.label}__${dest.label}__${vehicle}`,
      originLabel: origin.label,
      destLabel: dest.label,
      vehicleCategory: vehicle,
      data: plan,
      cachedAt: new Date().toISOString(),
    });
    setSavedNotice('Route snapshot saved to IndexedDB for offline viewing.');
  };

  const selectedRoute = plan?.routes[selectedIdx];

  return (
    <div className="mx-auto max-w-[1600px] px-4 py-6 lg:px-6">
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Controls & Comparison */}
        <div className="space-y-4 lg:col-span-5">
          <div className="rounded-3xl border border-[#102F36]/10 bg-white p-5 shadow-sm">
            <h1 className="flex items-center gap-2 text-xl font-bold">
              <Compass className="h-5 w-5 text-[#102F36]" /> Risk-Aware Route Planner
            </h1>
            <p className="mt-1 text-xs text-[#102F36]/65">
              Compare real driving routes across distance, ETA, peak segment risk, and missing-data coverage for{' '}
              <strong className="capitalize">{vehicle.replace('_', ' ')}</strong>.
            </p>

            {/* Quick presets */}
            <div className="mt-3 flex flex-wrap gap-1.5">
              {PRESETS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => {
                    setOrigin(p.origin);
                    setDest(p.dest);
                    setOriginQuery(p.origin.label);
                    setDestQuery(p.dest.label);
                    setOriginResults([]);
                    setDestResults([]);
                    void runPlan(p.origin, p.dest);
                  }}
                  className="rounded-lg bg-[#D8EFF0]/70 px-2.5 py-1 text-[11px] font-medium text-[#102F36] hover:bg-[#E6FF58]/60"
                >
                  {p.label.split(' (')[0]}
                </button>
              ))}
            </div>

            <div className="mt-4 space-y-3">
              <div className="relative">
                <label className="text-xs font-semibold">Origin</label>
                <input
                  value={originQuery}
                  onChange={(e) => void searchPlace(e.target.value, 'origin')}
                  className="mt-1 w-full rounded-xl border border-[#102F36]/20 px-3 py-2 text-sm outline-none focus:border-[#102F36]"
                  placeholder="Search starting point..."
                />
                {originResults.length > 0 && (
                  <div className="absolute z-20 mt-1 w-full rounded-xl border border-[#102F36]/15 bg-white shadow-lg">
                    {originResults.map((r, i) => (
                      <button
                        key={i}
                        type="button"
                        onClick={() => {
                          setOrigin(r);
                          setOriginQuery(r.label);
                          setOriginResults([]);
                        }}
                        className="block w-full px-3 py-2 text-left text-xs hover:bg-[#D8EFF0]/50"
                      >
                        {r.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="relative">
                <label className="text-xs font-semibold">Destination</label>
                <input
                  value={destQuery}
                  onChange={(e) => void searchPlace(e.target.value, 'dest')}
                  className="mt-1 w-full rounded-xl border border-[#102F36]/20 px-3 py-2 text-sm outline-none focus:border-[#102F36]"
                  placeholder="Search destination..."
                />
                {destResults.length > 0 && (
                  <div className="absolute z-20 mt-1 w-full rounded-xl border border-[#102F36]/15 bg-white shadow-lg">
                    {destResults.map((r, i) => (
                      <button
                        key={i}
                        type="button"
                        onClick={() => {
                          setDest(r);
                          setDestQuery(r.label);
                          setDestResults([]);
                        }}
                        className="block w-full px-3 py-2 text-left text-xs hover:bg-[#D8EFF0]/50"
                      >
                        {r.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <button
                onClick={() => void runPlan()}
                disabled={loading}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#102F36] py-2.5 text-sm font-bold text-[#E6FF58] hover:opacity-95 disabled:opacity-60"
              >
                <Navigation2 className="h-4 w-4" />
                {loading ? 'Analyzing Real Routes...' : 'Compare Safer Routes'}
              </button>
            </div>

            {error && (
              <div className="mt-3 rounded-xl border border-red-300 bg-red-50 p-2.5 text-xs text-red-800">{error}</div>
            )}
          </div>

          {plan && (
            <div className="space-y-3">
              <div className="flex items-center justify-between px-1">
                <span className="text-xs font-semibold text-[#102F36]/70">
                  {plan.routes.length} feasible route(s) · {plan.routes[0]?.provider}
                </span>
                <button
                  onClick={() => void saveOffline()}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#102F36]/20 bg-white px-2.5 py-1 text-xs font-semibold hover:bg-[#D8EFF0]"
                >
                  <Bookmark className="h-3.5 w-3.5" /> Save Offline
                </button>
              </div>
              {savedNotice && (
                <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-800">
                  {savedNotice}
                </div>
              )}

              {plan.routes.map((r) => (
                <button
                  key={r.route_index}
                  onClick={() => setSelectedIdx(r.route_index)}
                  className={`w-full rounded-2xl border p-4 text-left transition ${
                    selectedIdx === r.route_index
                      ? 'border-[#102F36] bg-[#102F36] text-[#F4F3E9] shadow-lg'
                      : 'border-[#102F36]/10 bg-white text-[#102F36] hover:bg-[#D8EFF0]/30'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-base font-bold">{r.label}</span>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                        !r.vehicle_suitable
                          ? 'bg-red-600 text-white'
                          : r.badge.includes('Lower Estimated Risk')
                            ? 'bg-[#E6FF58] text-[#102F36]'
                            : 'bg-white/15 text-current'
                      }`}
                    >
                      {r.badge}
                    </span>
                  </div>

                  <div className="mt-3 grid grid-cols-3 gap-2 font-[JetBrains_Mono] text-xs">
                    <div>
                      <div className="text-[10px] opacity-70">DISTANCE</div>
                      <div className="text-sm font-bold">{r.distance_km} km</div>
                    </div>
                    <div>
                      <div className="flex items-center gap-1 text-[10px] opacity-70">
                        <Clock className="h-3 w-3" /> ETA
                      </div>
                      <div className="text-sm font-bold">{r.duration_min} min</div>
                    </div>
                    <div>
                      <div className="text-[10px] opacity-70">COVERAGE</div>
                      <div className="text-sm font-bold">{r.data_coverage_pct}%</div>
                    </div>
                  </div>

                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2">
                      <span className="opacity-75">Peak Segment:</span>
                      <RiskBadge category={r.peak_segment_risk} compact />
                    </div>
                    <span className="font-[JetBrains_Mono] text-[11px]">
                      {r.verified_hazard_count} verified hazard(s)
                    </span>
                  </div>

                  {/* Exposure bar */}
                  <div className="mt-3 flex h-2 overflow-hidden rounded-full bg-slate-200">
                    {(['low', 'medium', 'high', 'unknown'] as const).map((k) => {
                      const pct = (r.breakdown_m[k] / Math.max(r.distance_m, 1)) * 100;
                      return (
                        <div
                          key={k}
                          style={{ width: `${pct}%`, backgroundColor: RISK_HEX[k] }}
                          title={`${k}: ${(r.breakdown_m[k] / 1000).toFixed(2)} km`}
                        />
                      );
                    })}
                  </div>
                </button>
              ))}

              <div className="rounded-xl bg-[#D8EFF0]/60 p-3 text-[11px] text-[#102F36]/80">
                {plan.safety_wording_note}
              </div>
            </div>
          )}
        </div>

        {/* Map & Hotspot Breakdown */}
        <div className="space-y-4 lg:col-span-7">
          <div className="h-[480px] overflow-hidden rounded-3xl border border-[#102F36]/15 shadow-sm">
            <div ref={mapContainerRef} className="h-full w-full" />
          </div>

          {selectedRoute && (
            <div className="rounded-3xl border border-[#102F36]/10 bg-white p-5">
              <h2 className="text-lg font-bold">
                {selectedRoute.label} — Peak Exposure & Hotspots
              </h2>
              {!selectedRoute.vehicle_suitable && (
                <div className="mt-2 flex items-start gap-2 rounded-xl border border-red-300 bg-red-50 p-3 text-xs text-red-800">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{selectedRoute.prohibition_reasons.join(' · ')}</span>
                </div>
              )}
              {selectedRoute.critical_hotspots.length === 0 ? (
                <p className="mt-2 text-xs text-[#102F36]/70">
                  No high-risk segments detected in matched corridor coverage ({selectedRoute.unknown_coverage_pct}% of
                  this route lies outside curated OSM segment coverage and is marked Unknown).
                </p>
              ) : (
                <div className="mt-3 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[#102F36]/10 text-[10px] uppercase text-[#102F36]/60">
                      <tr>
                        <th className="py-2 pr-3">Segment</th>
                        <th className="py-2 pr-3">Length</th>
                        <th className="py-2 pr-3">Risk</th>
                        <th className="py-2">Primary Factor</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#102F36]/5">
                      {selectedRoute.critical_hotspots.map((hs) => (
                        <tr key={hs.segment_id}>
                          <td className="py-2 pr-3 font-medium">{hs.road_name}</td>
                          <td className="py-2 pr-3 font-[JetBrains_Mono]">{(hs.length_m / 1000).toFixed(2)} km</td>
                          <td className="py-2 pr-3">
                            <RiskBadge category={hs.risk_category} compact />
                          </td>
                          <td className="py-2 text-[#102F36]/75">{hs.reason}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
