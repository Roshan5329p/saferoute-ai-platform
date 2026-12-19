import { AlertTriangle, HelpCircle, OctagonAlert, ShieldCheck } from 'lucide-react';
import type { RiskCategory } from '../types/api';

const RISK_CONFIG: Record<
  RiskCategory,
  { label: string; bg: string; text: string; border: string; Icon: typeof ShieldCheck }
> = {
  low: {
    label: 'Low Risk',
    bg: 'bg-green-50',
    text: 'text-green-800',
    border: 'border-green-300',
    Icon: ShieldCheck,
  },
  medium: {
    label: 'Medium Risk',
    bg: 'bg-amber-50',
    text: 'text-amber-800',
    border: 'border-amber-300',
    Icon: AlertTriangle,
  },
  high: {
    label: 'High Risk',
    bg: 'bg-red-50',
    text: 'text-red-800',
    border: 'border-red-300',
    Icon: OctagonAlert,
  },
  unknown: {
    label: 'Unknown / Insufficient Data',
    bg: 'bg-slate-100',
    text: 'text-slate-700',
    border: 'border-slate-300',
    Icon: HelpCircle,
  },
};

export const RISK_HEX: Record<RiskCategory, string> = {
  low: '#16A34A',
  medium: '#D97706',
  high: '#DC2626',
  unknown: '#64748B',
};

export function RiskBadge({
  category,
  compact = false,
}: {
  category: RiskCategory;
  compact?: boolean;
}) {
  const cfg = RISK_CONFIG[category] ?? RISK_CONFIG.unknown;
  const Icon = cfg.Icon;
  const text = compact && category === 'unknown' ? 'Unknown Data' : cfg.label;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${cfg.bg} ${cfg.text} ${cfg.border}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" />
      <span>{text}</span>
    </span>
  );
}
