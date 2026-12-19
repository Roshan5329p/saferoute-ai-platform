import { useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { apiRequest, getSelectedVehicle } from '../../src/api/client';
import { COLORS, riskColor, riskLabel, type RiskCategory } from '../../src/theme/tokens';

interface SegProfile {
  segment_id: string;
  road_name: string;
  final_risk_category: RiskCategory;
  confidence_level: string;
  ml_prediction: { ml_severity_probability: number | null; limitations_note: string };
  speed_advisory: { recommended_max_kph: number | null; disclaimer: string };
  precautions: string[];
}

export default function SegmentProfileScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [profile, setProfile] = useState<SegProfile | null>(null);

  useEffect(() => {
    if (!id) return;
    apiRequest<SegProfile>(`/segments/${id}?vehicle=${getSelectedVehicle()}`)
      .then(setProfile)
      .catch(() => {});
  }, [id]);

  if (!profile) {
    return (
      <View style={styles.container}>
        <Text style={styles.text}>Loading segment profile...</Text>
      </View>
    );
  }

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      <Text style={styles.id}>{profile.segment_id}</Text>
      <Text style={styles.title}>{profile.road_name}</Text>
      <View style={[styles.badge, { backgroundColor: riskColor(profile.final_risk_category) }]}>
        <Text style={styles.badgeText}>{riskLabel(profile.final_risk_category)}</Text>
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>Cautious Speed Advisory</Text>
        <Text style={styles.big}>
          {profile.speed_advisory.recommended_max_kph ? `≤ ${profile.speed_advisory.recommended_max_kph} km/h` : 'Observe posted signs'}
        </Text>
        <Text style={styles.note}>{profile.speed_advisory.disclaimer}</Text>
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>ML Calibrated Severity Prior</Text>
        <Text style={styles.big}>
          {profile.ml_prediction.ml_severity_probability !== null
            ? `${(profile.ml_prediction.ml_severity_probability * 100).toFixed(1)}%`
            : 'Insufficient Data'}
        </Text>
        <Text style={styles.note}>{profile.ml_prediction.limitations_note}</Text>
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>Precautions</Text>
        {profile.precautions.map((p, i) => (
          <Text key={i} style={styles.text}>• {p}</Text>
        ))}
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.deepTeal },
  content: { padding: 20, gap: 12 },
  id: { color: COLORS.electricLime, fontSize: 12, fontWeight: '700' },
  title: { color: COLORS.warmOffwhite, fontSize: 24, fontWeight: '800' },
  badge: { alignSelf: 'flex-start', paddingHorizontal: 12, paddingVertical: 6, borderRadius: 99 },
  badgeText: { color: '#fff', fontWeight: '800', fontSize: 12 },
  card: { backgroundColor: '#19404A', borderRadius: 16, padding: 16, gap: 6 },
  cardTitle: { color: COLORS.icyBlue, fontSize: 12, fontWeight: '700' },
  big: { color: COLORS.electricLime, fontSize: 24, fontWeight: '800' },
  text: { color: COLORS.warmOffwhite, fontSize: 14, lineHeight: 20 },
  note: { color: COLORS.icyBlue, fontSize: 11, lineHeight: 16 },
});
