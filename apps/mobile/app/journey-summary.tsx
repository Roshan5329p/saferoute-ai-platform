import { router } from 'expo-router';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { COLORS } from '../src/theme/tokens';

export default function JourneySummaryScreen() {
  return (
    <View style={styles.container}>
      <Text style={styles.title}>Journey Complete</Text>
      <Text style={styles.body}>
        Thank you for riding defensively with SafeRoute AI. Real trip telemetry, alerts, and distance metrics are
        persisted via `/navigation/journeys` when authenticated on a physical Android device.
      </Text>
      <TouchableOpacity style={styles.btn} onPress={() => router.replace('/(tabs)/home')}>
        <Text style={styles.btnText}>Return Home</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.deepTeal, padding: 24, justifyContent: 'center', gap: 16 },
  title: { color: COLORS.electricLime, fontSize: 32, fontWeight: '800' },
  body: { color: COLORS.icyBlue, fontSize: 15, lineHeight: 22 },
  btn: { backgroundColor: COLORS.electricLime, paddingVertical: 15, borderRadius: 14, alignItems: 'center' },
  btnText: { color: COLORS.deepTeal, fontWeight: '800', fontSize: 16 },
});
