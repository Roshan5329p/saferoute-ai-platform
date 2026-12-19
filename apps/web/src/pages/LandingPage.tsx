import { ArrowRight, Brain, CloudRain, Compass, MapPinned, ShieldCheck, Smartphone, WifiOff } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useApp } from '../context/AppContext';

export default function LandingPage() {
  const { backendStatus } = useApp();

  return (
    <div className="min-h-[calc(100vh-4rem)]">
      {/* Editorial Hero */}
      <section className="topo-bg px-6 py-16 text-[#F4F3E9] lg:py-24">
        <div className="mx-auto max-w-7xl">
          <div className="grid items-center gap-12 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <div className="inline-flex items-center gap-2 rounded-full border border-[#E6FF58]/30 bg-[#E6FF58]/10 px-3 py-1 font-[JetBrains_Mono] text-xs text-[#E6FF58]">
                <span>IIT Madras Road Safety Hackathon</span>
                <span>·</span>
                <span>Safer Speeds</span>
              </div>
              <h1 className="mt-6 text-4xl font-bold leading-[1.08] tracking-tight sm:text-5xl lg:text-6xl">
                Predict the Risk.
                <br />
                <span className="text-[#E6FF58]">Navigate Safer.</span>
                <br />
                Protect Every Journey.
              </h1>
              <p className="mt-5 max-w-2xl text-base leading-relaxed text-[#D8EFF0] sm:text-lg">
                SafeRoute AI adds an explainable road-safety intelligence layer to everyday navigation — combining
                calibrated ML crash-severity priors, OpenStreetMap highway geometry, live weather, vehicle-specific
                risk rules, and verified community hazards across Tamil Nadu corridors.
              </p>

              <div className="mt-8 flex flex-wrap gap-3">
                <Link
                  to="/dashboard"
                  className="inline-flex items-center gap-2 rounded-xl bg-[#E6FF58] px-6 py-3 text-sm font-bold text-[#102F36] shadow-lg transition hover:brightness-95"
                >
                  Open Live Risk Map <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  to="/routes"
                  className="inline-flex items-center gap-2 rounded-xl border border-[#D8EFF0]/30 bg-white/8 px-6 py-3 text-sm font-semibold text-[#F4F3E9] transition hover:bg-white/15"
                >
                  <Compass className="h-4 w-4 text-[#E6FF58]" /> Plan Safer Route
                </Link>
                <Link
                  to="/analytics"
                  className="inline-flex items-center gap-2 rounded-xl border border-white/15 px-5 py-3 text-sm font-medium text-[#D8EFF0] hover:bg-white/10"
                >
                  Inspect ML Validation
                </Link>
              </div>

              <div className="mt-6 flex flex-wrap items-center gap-4 text-xs text-[#D8EFF0]/80">
                <span className="inline-flex items-center gap-1.5">
                  <span
                    className={`h-2 w-2 rounded-full ${
                      backendStatus === 'connected' ? 'bg-emerald-400' : 'bg-amber-400'
                    }`}
                  />
                  Intelligence API: {backendStatus === 'connected' ? 'Connected (ML v2.0.0)' : 'Offline / Cached Ready'}
                </span>
                <span>101 real OSM road segments loaded</span>
                <span>Zero-leakage temporal & spatial CV</span>
              </div>
            </div>

            {/* Right visual card */}
            <div className="lg:col-span-5">
              <div className="rounded-3xl border border-white/15 bg-white/5 p-6 backdrop-blur-sm">
                <div className="flex items-center justify-between text-xs text-[#D8EFF0]">
                  <span className="font-[JetBrains_Mono] uppercase tracking-wider">Risk Legend (WCAG Safe)</span>
                  <span className="rounded bg-[#E6FF58] px-2 py-0.5 font-semibold text-[#102F36]">
                    5-Layer Engine
                  </span>
                </div>
                <div className="mt-4 space-y-3">
                  {[
                    { c: 'bg-[#16A34A]', label: 'Low Risk', desc: 'Lower estimated severity prior & verified highway geometry' },
                    { c: 'bg-[#D97706]', label: 'Medium Risk', desc: 'Elevated weather, curvature, night-time, or traffic caution' },
                    { c: 'bg-[#DC2626]', label: 'High Risk', desc: 'Verified high-severity hazard, sharp curve, or HGV conflict' },
                    { c: 'bg-[#64748B]', label: 'Unknown / Insufficient Data', desc: 'Missing OSM or weather inputs — NEVER marked Low Risk' },
                  ].map((item) => (
                    <div key={item.label} className="flex items-start gap-3 rounded-xl bg-black/25 p-3">
                      <span className={`mt-1 h-3 w-3 shrink-0 rounded-full ${item.c}`} />
                      <div>
                        <div className="text-sm font-semibold text-white">{item.label}</div>
                        <div className="text-xs text-[#D8EFF0]/80">{item.desc}</div>
                      </div>
                    </div>
                  ))}
                </div>
                <div className="mt-4 rounded-xl border border-[#C99BFA]/30 bg-[#C99BFA]/10 p-3 text-xs text-[#F4F3E9]">
                  <strong>Scientific Honesty Guarantee:</strong> ML outputs represent a calibrated conditional severity
                  prior <em>if a crash occurs</em> — never a fabricated “100% safe” promise.
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Capabilities grid */}
      <section className="mx-auto max-w-7xl px-6 py-16">
        <h2 className="text-3xl font-bold tracking-tight">Built for Indian Highways & Rural Connectivity</h2>
        <p className="mt-2 max-w-2xl text-sm text-[#102F36]/75">
          Every layer separates verified evidence, calibrated ML inference, deterministic rules, and missing coverage.
        </p>

        <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
          {[
            {
              Icon: Brain,
              title: 'Calibrated ML + SHAP',
              body: 'Regularized Random Forest + Isotonic calibration trained on 4,052 deduplicated NHAI highway records (Zenodo 16946653).',
            },
            {
              Icon: MapPinned,
              title: 'Real OSM Road Geometry',
              body: 'Curvature, estimated curve radius, junction density, and missing-tag detection across Chennai OMR, ECR, NH-32 & NH-544.',
            },
            {
              Icon: CloudRain,
              title: 'Live Context & Honesty',
              body: 'Real-time Open-Meteo HTTPS weather; live traffic via TomTom only when keyed — otherwise explicitly marked unavailable.',
            },
            {
              Icon: WifiOff,
              title: 'Offline PWA & Sync Queue',
              body: 'Workbox app-shell caching plus IndexedDB (Dexie.js) route/hazard snapshots and idempotent hazard report queueing.',
            },
          ].map(({ Icon, title, body }) => (
            <div key={title} className="rounded-2xl border border-[#102F36]/10 bg-white p-6 shadow-sm">
              <div className="inline-flex rounded-xl bg-[#D8EFF0] p-2.5 text-[#102F36]">
                <Icon className="h-5 w-5" />
              </div>
              <h3 className="mt-4 text-lg font-bold">{title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-[#102F36]/75">{body}</p>
            </div>
          ))}
        </div>

        {/* Multi-vehicle strip */}
        <div className="mt-12 grid gap-4 rounded-3xl bg-[#D8EFF0] p-8 lg:grid-cols-3">
          <div>
            <div className="font-[JetBrains_Mono] text-xs font-semibold uppercase text-[#102F36]/70">
              Multi-Vehicle Intelligence
            </div>
            <h3 className="mt-2 text-2xl font-bold">Tailored to how you ride or drive.</h3>
          </div>
          <div className="space-y-2 text-sm lg:col-span-2 lg:grid lg:grid-cols-3 lg:gap-4 lg:space-y-0">
            <div className="rounded-2xl bg-white/90 p-4">
              <div className="font-bold">Two-Wheelers</div>
              <p className="mt-1 text-xs text-[#102F36]/75">Potholes, loose gravel, oil spills, wet roads, unlit curves & VRU vulnerability.</p>
            </div>
            <div className="rounded-2xl bg-white/90 p-4">
              <div className="font-bold">Cars</div>
              <p className="mt-1 text-xs text-[#102F36]/75">Visibility, flooding, sharp bends, high junction density & road-surface hazards.</p>
            </div>
            <div className="rounded-2xl bg-white/90 p-4">
              <div className="font-bold">Heavy Vehicles</div>
              <p className="mt-1 text-xs text-[#102F36]/75">Width, HGV restrictions, narrow stretches & prohibition flags — never unsafe detours.</p>
            </div>
          </div>
        </div>

        {/* Footer callout */}
        <div className="mt-12 flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[#102F36]/10 bg-white px-6 py-5 text-sm">
          <div className="flex items-center gap-3">
            <ShieldCheck className="h-5 w-5 text-emerald-700" />
            <span>
              <strong>Shared Backend Architecture:</strong> Web (Cloudflare Pages) & Mobile (Expo React Native) share the
              exact same FastAPI + PostGIS + ML v2 engine.
            </span>
          </div>
          <div className="flex items-center gap-2 font-[JetBrains_Mono] text-xs text-[#102F36]/70">
            <Smartphone className="h-4 w-4" /> Android Expo companion in <code>apps/mobile</code>
          </div>
        </div>
      </section>
    </div>
  );
}
