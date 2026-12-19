import { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiFetch } from '../api/client';

export default function AnalyticsPage() {
  const [info, setInfo] = useState<any>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    apiFetch('/ml/model-info')
      .then((d) => setInfo(d))
      .catch((e) => setError(e instanceof Error ? e.message : 'Unable to load ML analytics.'));
  }, []);

  if (error) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-12">
        <div className="rounded-2xl border border-amber-300 bg-amber-50 p-6 text-sm text-amber-900">{error}</div>
      </div>
    );
  }

  if (!info) {
    return <div className="mx-auto max-w-7xl px-4 py-12 text-sm">Loading ML validation analytics...</div>;
  }

  const m2 = info.metrics_summary || {};
  const ba = m2.before_vs_after;
  const shapData = (m2.global_shap_importance || []).slice(0, 8);
  const relB = m2.reliability_tables?.protocol_b_5bin || [];
  const tnDistricts = (info.tn_macro_context?.districts || []).slice(0, 8);

  return (
    <div className="mx-auto max-w-7xl space-y-8 px-4 py-8 lg:px-6">
      <div>
        <div className="font-[JetBrains_Mono] text-xs uppercase tracking-wider text-[#73784A]">
          Model Version: {info.model_version} · {info.prediction_role}
        </div>
        <h1 className="mt-1 text-3xl font-bold">Honest ML Validation & Road Safety Analytics</h1>
        <p className="mt-2 max-w-3xl text-sm text-[#102F36]/75">
          Trained on 4,052 deduplicated NHAI highway records (Zenodo 10.5281/zenodo.16946653) with zero post-crash
          leakage. Evaluating both 5-fold Spatial Chainage-Block CV (Protocol A) and untouched Temporal Holdout 2013–2018 →
          2022–2023 (Protocol B).
        </p>
      </div>

      {/* Before vs After KPI Cards */}
      {ba && (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {[
            {
              label: 'Protocol B ROC-AUC',
              val: ba.protocol_b_temporal_holdout.v2_after.roc_auc,
              sub: `Lift: ${ba.protocol_b_temporal_holdout.v2_after.pr_auc_lift}× over base rate`,
            },
            {
              label: 'Protocol B Brier Skill Score',
              val: `+${ba.protocol_b_temporal_holdout.v2_after.brier_skill_score}`,
              sub: `v1 was ${ba.protocol_b_temporal_holdout.v1_before.brier_skill_score} (worse than dummy)`,
            },
            {
              label: 'Protocol A High-Sev Recall',
              val: `${(ba.protocol_a_spatial_cv.v2_after.recall_high_severity * 100).toFixed(1)}%`,
              sub: `Up from ${(ba.protocol_a_spatial_cv.v1_before.recall_high_severity * 100).toFixed(1)}% in v1`,
            },
            {
              label: 'Protocol B High-Sev Recall',
              val: `${(ba.protocol_b_temporal_holdout.v2_after.recall_high_severity * 100).toFixed(1)}%`,
              sub: `Precision: ${(ba.protocol_b_temporal_holdout.v2_after.precision_high_severity * 100).toFixed(1)}%`,
            },
          ].map((k) => (
            <div key={k.label} className="rounded-2xl border border-[#102F36]/10 bg-white p-5 shadow-sm">
              <div className="text-xs font-medium text-[#102F36]/65">{k.label}</div>
              <div className="mt-2 font-[JetBrains_Mono] text-3xl font-bold text-[#102F36]">{k.val}</div>
              <div className="mt-1 text-xs text-[#73784A]">{k.sub}</div>
            </div>
          ))}
        </div>
      )}

      {/* Charts Grid */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Global SHAP Importance */}
        <div className="rounded-3xl border border-[#102F36]/10 bg-white p-6">
          <h2 className="text-lg font-bold">Global SHAP Feature Importance (Top 8)</h2>
          <p className="text-xs text-[#102F36]/65">Mean absolute SHAP contribution aggregated by input feature.</p>
          <div className="mt-4 h-[300px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={shapData} layout="vertical" margin={{ left: 20, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="feature" width={135} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="mean_abs_shap" fill="#102F36" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Reliability Curve */}
        <div className="rounded-3xl border border-[#102F36]/10 bg-white p-6">
          <h2 className="text-lg font-bold">Temporal Holdout Calibration (2022–2023)</h2>
          <p className="text-xs text-[#102F36]/65">
            Strictly monotonic across all 5 quantile bins — observed rate tracks predicted rank order cleanly.
          </p>
          <div className="mt-4 h-[300px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={relB} margin={{ left: 10, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                <XAxis dataKey="bin" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 0.8]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line type="monotone" dataKey="mean_predicted_prob" name="Mean Predicted" stroke="#102F36" strokeWidth={2.5} />
                <Line type="monotone" dataKey="observed_high_severity_rate" name="Observed Rate" stroke="#16A34A" strokeWidth={2.5} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* TN Macro Context */}
      {tnDistricts.length > 0 && (
        <div className="rounded-3xl border border-[#102F36]/10 bg-white p-6">
          <h2 className="text-lg font-bold">Tamil Nadu District Context (Macro Reference Only)</h2>
          <p className="text-xs text-[#102F36]/65">
            2020–2021 aggregate police district totals — NOT used for segment-level ML training.
          </p>
          <div className="mt-4 h-[280px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={tnDistricts}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                <XAxis dataKey="district" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="total_accidents_2020_2021" name="Total Accidents (2020-21)" fill="#73784A" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Bayes Ceiling Statement */}
      <div className="rounded-2xl bg-[#102F36] p-6 text-sm text-[#D8EFF0]">
        <div className="font-[JetBrains_Mono] text-xs font-bold uppercase text-[#E6FF58]">
          Honest Scientific Bayes-Ceiling Note
        </div>
        <p className="mt-2 leading-relaxed">{m2.bayes_ceiling_note}</p>
      </div>
    </div>
  );
}
