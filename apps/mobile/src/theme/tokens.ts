export const COLORS = {
  deepTeal: '#102F36',
  electricLime: '#E6FF58',
  icyBlue: '#D8EFF0',
  warmOffwhite: '#F4F3E9',
  mutedOlive: '#73784A',
  softLavender: '#C99BFA',

  // Semantic Risk Palette — strictly separate from brand colours
  riskLow: '#16A34A',
  riskMedium: '#D97706',
  riskHigh: '#DC2626',
  riskUnknown: '#64748B',
} as const;

export type RiskCategory = 'low' | 'medium' | 'high' | 'unknown';
export type VehicleCategory = 'two_wheeler' | 'car' | 'heavy_vehicle';

export function riskColor(cat: RiskCategory): string {
  switch (cat) {
    case 'low':
      return COLORS.riskLow;
    case 'medium':
      return COLORS.riskMedium;
    case 'high':
      return COLORS.riskHigh;
    default:
      return COLORS.riskUnknown;
  }
}

export function riskLabel(cat: RiskCategory): string {
  switch (cat) {
    case 'low':
      return 'Low Risk';
    case 'medium':
      return 'Medium Risk';
    case 'high':
      return 'High Risk';
    default:
      return 'Unknown / Insufficient Data';
  }
}
