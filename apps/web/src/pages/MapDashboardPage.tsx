import { CloudRain, Layers, MapPin, RefreshCw, ShieldCheck } from 'lucide-react';
import maplibregl from 'maplibre-gl';
import { useCallback, useEffect, useRef, useState } from 'react';
import { apiFetch, MAP_STYLE_URL } from '../api/client';
import { RISK_HEX, RiskBadge } from '../components/RiskBadge';
import { SegmentProfileDrawer } from '../components/SegmentProfileDrawer';
import { useApp } from '../context/AppContext';
import { offlineDb } from '../db/offlineDb';
import type { HazardItem, SegmentGeoJSON, SegmentProfile, TrafficContext, WeatherContext } from '../types/api';

const CORRIDOR_VIEWS: Array<{ id: string; label: string; center: [number, number]; zoom: number }> = [
  { id: 'all_chennai', label: 'Chennai Corridors (OMR / ECR / NH-32)', center: [80.17, 12.82], zoom: 10 },
  { id: 'tn_nh544_chengapally_walayar', label: 'NH-544 (Chengapally–Walayar)', center: [77.15, 10.98], zoom: 10 },
  { id: 'chennai_rural_link', label: 'Sparse Rural Link (Unknown Demo)', center: [80.236, 12.788], zoom: 13 },
];

export default function MapDashboardPage() {
  const { vehicle } = useApp();
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const hazardMarkersRef = useRef<maplibregl.Marker[]>([]);

  const [segments, setSegments] = useState<SegmentGeoJSON | null>(null);
  const [hazards, setHazards] = useState<HazardItem[]>([]);
  const [weather, setWeather] = useState<WeatherContext | null>(null);
  const [traffic, setTraffic] = useState<TrafficContext | null>(null);
  const [loading, setLoading] = useState(true);
  const [cachedAt, setCachedAt] = useState<string | null>(null);
  const [activeCorridor, setActiveCorridor] = useState('all_chennai');
  const [riskFilter, setRiskFilter] = useState<Record<string, boolean>>({
    low: true,
    medium: true,
    high: true,
    unknown: true,
  });

  const [selectedProfile, setSelectedProfile] = useState<SegmentProfile | null>(null);
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileCachedAt, setProfileCachedAt] = useState<string | null>(null);

  const openSegmentProfile = useCallback(
    async (segmentId: string) => {
      setProfileLoading(true);
      setProfileCachedAt(null);
      setSelectedProfile(null);
      try {
        const prof = await apiFetch<SegmentProfile>(`/segments/${segmentId}?vehicle=${vehicle}`);
        setSelectedProfile(prof);
        await offlineDb.cachedProfiles.put({
          segmentId,
          vehicle,
          data: prof,
          cachedAt: new Date().toISOString(),
        });
      } catch {
        const cached = await offlineDb.cachedProfiles.get(segmentId);
        if (cached) {
          setSelectedProfile(cached.data);
          setProfileCachedAt(cached.cachedAt);
        }
      } finally {
        setProfileLoading(false);
      }
    },
    [vehicle],
  );

  const loadData = useCallback(async () => {
    setLoading(true);
    setCachedAt(null);
    const cacheKey = `segments_${vehicle}`;
    try {
      const [fc, hz, wx, tf] = await Promise.all([
        apiFetch<SegmentGeoJSON>(`/segments?vehicle=${vehicle}`),
        apiFetch<HazardItem[]>('/reports'),
        apiFetch<WeatherContext>('/context/weather?lat=12.9915&lon=80.2337'),
        apiFetch<TrafficContext>('/context/traffic?lat=12.9915&lon=80.2337'),
      ]);
      setSegments(fc);
      setHazards(hz);
      setWeather(wx);
      setTraffic(tf);
      const now = new Date().toISOString();
      await offlineDb.cachedSegments.put({ key: cacheKey, data: fc, cachedAt: now });
      await offlineDb.cachedHazards.put({ key: 'all_hazards', data: hz, cachedAt: now });
    } catch {
      const cs = await offlineDb.cachedSegments.get(cacheKey);
      const ch = await offlineDb.cachedHazards.get('all_hazards');
      if (cs) {
        setSegments(cs.data);
        setCachedAt(cs.cachedAt);
      }
      if (ch) setHazards(ch.data);
    } finally {
      setLoading(false);
    }
  }, [vehicle]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Initialize MapLibre once
  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: mapContainerRef.current,
      style: MAP_STYLE_URL,
      center: [80.17, 12.82],
      zoom: 10,
      attributionControl: { compact: true },
    });
    map.addControl(new maplibregl.NavigationControl(), 'bottom-right');
    mapRef.current = map;

    map.on('load', () => {
      map.addSource('saferoute-segments', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] },
      });
      map.addLayer({
        id: 'saferoute-segments-casing',
        type: 'line',
        source: 'saferoute-segments',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#102F36', 'line-width': 8, 'line-opacity': 0.35 },
      });
      map.addLayer({
        id: 'saferoute-segments-line',
        type: 'line',
        source: 'saferoute-segments',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: {
          'line-width': 5.5,
          'line-color': [
            'match',
            ['get', 'risk_category'],
            'low',
            RISK_HEX.low,
            'medium',
            RISK_HEX.medium,
            'high',
            RISK_HEX.high,
            RISK_HEX.unknown,
          ],
        },
      });
      map.on('mouseenter', 'saferoute-segments-line', () => {
        map.getCanvas().style.cursor = 'pointer';
      });
      map.on('mouseleave', 'saferoute-segments-line', () => {
        map.getCanvas().style.cursor = '';
      });
    });

    return () => {
      hazardMarkersRef.current.forEach((m) => m.remove());
      hazardMarkersRef.current = [];
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Click handler kept fresh with active vehicle
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const onClick = (e: maplibregl.MapLayerMouseEvent) => {
      const feat = e.features?.[0];
      const segId = feat?.properties?.segment_id;
      if (segId) void openSegmentProfile(String(segId));
    };
    map.on('click', 'saferoute-segments-line', onClick);
    return () => {
      map.off('click', 'saferoute-segments-line', onClick);
    };
  }, [openSegmentProfile]);

  // Update GeoJSON source whenever segments or filters change
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !segments) return;
    const filtered: GeoJSON.FeatureCollection = {
      type: 'FeatureCollection',
      features: segments.features.filter((f) => riskFilter[f.properties.risk_category]) as GeoJSON.Feature[],
    };
    const apply = () => {
      const src = map.getSource('saferoute-segments') as maplibregl.GeoJSONSource | undefined;
      if (src) src.setData(filtered);
    };
    if (map.isStyleLoaded()) apply();
    else map.once('load', apply);
  }, [segments, riskFilter]);

  // Update hazard markers
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    hazardMarkersRef.current.forEach((m) => m.remove());
    hazardMarkersRef.current = [];
    for (const h of hazards) {
      if (h.status === 'rejected' || h.status === 'resolved') continue;
      const el = document.createElement('div');
      el.className = 'flex h-6 w-6 cursor-pointer items-center justify-center rounded-full border-2 border-white shadow-md text-[10px] font-bold text-white';
      el.style.backgroundColor = h.status === 'verified' ? '#DC2626' : '#D97706';
      el.textContent = h.status === 'verified' ? '!' : '?';
      const popup = new maplibregl.Popup({ offset: 14 }).setHTML(
        `<div class="text-xs"><div class="font-bold capitalize">${h.category.replace('_', ' ')}</div>` +
          `<div class="mt-0.5 font-semibold ${h.status === 'verified' ? 'text-red-700' : 'text-amber-700'}">` +
          `${h.status === 'verified' ? 'Verified Hazard' : 'Unverified Community Report'}</div>` +
          `<p class="mt-1 text-slate-600">${h.description || ''}</p></div>`,
      );
      const marker = new maplibregl.Marker({ element: el }).setLngLat([h.lon, h.lat]).setPopup(popup).addTo(map);
      hazardMarkersRef.current.push(marker);
    }
  }, [hazards]);

  const counts = { low: 0, medium: 0, high: 0, unknown: 0 };
  segments?.features.forEach((f) => {
    counts[f.properties.risk_category] += 1;
  });

  const flyToCorridor = (c: (typeof CORRIDOR_VIEWS)[number]) => {
    setActiveCorridor(c.id);
    mapRef.current?.flyTo({ center: c.center, zoom: c.zoom, duration: 900 });
  };

  return (
    <div className="relative flex h-[calc(100vh-4rem)] flex-col lg:flex-row">
      {/* Desktop Left Sidebar */}
      <aside className="z-10 w-full shrink-0 overflow-y-auto border-b border-[#102F36]/10 bg-[#F4F3E9] p-4 lg:w-[340px] lg:border-b-0 lg:border-r">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-lg font-bold">Road-Risk Explorer</h1>
            <p className="text-xs text-[#102F36]/65">
              Click any coloured segment for ML + SHAP profile.
            </p>
          </div>
          <button
            onClick={() => void loadData()}
            className="rounded-lg border border-[#102F36]/15 bg-white p-2 hover:bg-[#D8EFF0]"
            title="Refresh live segment risks"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>

        {cachedAt && (
          <div className="mt-3 rounded-xl border border-amber-300 bg-amber-50 p-2.5 text-[11px] text-amber-900">
            Showing offline cached snapshot from {new Date(cachedAt).toLocaleString()}.
          </div>
        )}

        {/* Corridor jumps */}
        <div className="mt-4">
          <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[#102F36]/65">
            <MapPin className="h-3.5 w-3.5" /> Focus Corridors
          </div>
          <div className="mt-2 space-y-1.5">
            {CORRIDOR_VIEWS.map((c) => (
              <button
                key={c.id}
                onClick={() => flyToCorridor(c)}
                className={`w-full rounded-xl px-3 py-2 text-left text-xs font-medium transition ${
                  activeCorridor === c.id
                    ? 'bg-[#102F36] text-[#E6FF58]'
                    : 'border border-[#102F36]/10 bg-white hover:bg-[#D8EFF0]/50'
                }`}
              >
                {c.label}
              </button>
            ))}
          </div>
        </div>

        {/* Risk Filters */}
        <div className="mt-5">
          <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[#102F36]/65">
            <Layers className="h-3.5 w-3.5" /> Segment Risk Layers
          </div>
          <div className="mt-2 space-y-2">
            {(['low', 'medium', 'high', 'unknown'] as const).map((k) => (
              <label
                key={k}
                className="flex cursor-pointer items-center justify-between rounded-xl border border-[#102F36]/10 bg-white px-3 py-2"
              >
                <div className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={riskFilter[k]}
                    onChange={(e) => setRiskFilter((p) => ({ ...p, [k]: e.target.checked }))}
                    className="h-4 w-4 accent-[#102F36]"
                  />
                  <RiskBadge category={k} compact />
                </div>
                <span className="font-[JetBrains_Mono] text-xs font-bold">{counts[k]}</span>
              </label>
            ))}
          </div>
        </div>

        {/* Live Context */}
        <div className="mt-5 grid grid-cols-2 gap-2.5 text-xs">
          <div className="rounded-xl bg-[#D8EFF0] p-3">
            <div className="flex items-center gap-1 font-semibold">
              <CloudRain className="h-3.5 w-3.5" /> Weather
            </div>
            {weather?.status === 'available' ? (
              <div className="mt-1 font-[JetBrains_Mono] text-[11px]">
                <div>{weather.temp_c ?? '—'}°C · {weather.rain_mm ?? 0} mm</div>
                <div>Wind {weather.wind_kph ?? '—'} km/h</div>
              </div>
            ) : (
              <div className="mt-1 text-[11px] text-[#102F36]/70">Unavailable</div>
            )}
          </div>
          <div className="rounded-xl bg-[#D8EFF0] p-3">
            <div className="flex items-center gap-1 font-semibold">
              <ShieldCheck className="h-3.5 w-3.5" /> Traffic
            </div>
            {traffic?.status === 'available' ? (
              <div className="mt-1 font-[JetBrains_Mono] text-[11px]">
                {traffic.current_speed_kph} km/h
              </div>
            ) : (
              <div className="mt-1 text-[11px] text-[#102F36]/70">Unavailable</div>
            )}
          </div>
        </div>

        <div className="mt-4 rounded-xl border border-[#102F36]/10 bg-white p-3 text-[11px] text-[#102F36]/75">
          <strong>Hazard Pins:</strong> Red <span className="font-bold text-red-700">!</span> = Authority Verified ·
          Amber <span className="font-bold text-amber-700">?</span> = Unverified Pending Report.
        </div>
      </aside>

      {/* Full-Bleed Map */}
      <div className="relative flex-1 min-h-[420px]">
        <div ref={mapContainerRef} className="h-full w-full" />
        <div className="pointer-events-none absolute left-3 top-3 rounded-xl bg-[#102F36]/90 px-3 py-1.5 text-xs font-medium text-[#F4F3E9] shadow">
          Active Profile: <span className="font-bold text-[#E6FF58] capitalize">{vehicle.replace('_', ' ')}</span> ·{' '}
          {segments?.count ?? 0} segments
        </div>
      </div>

      {/* Segment Safety Profile Drawer */}
      <SegmentProfileDrawer
        profile={selectedProfile}
        loading={profileLoading}
        cachedAt={profileCachedAt}
        onClose={() => {
          setSelectedProfile(null);
          setProfileLoading(false);
        }}
      />
    </div>
  );
}
