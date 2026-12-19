import { router } from 'expo-router';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { COLORS } from '../src/theme/tokens';

export default function OnboardingScreen() {
  return (
    <View style={styles.container}>
      <View style={styles.badge}>
        <Text style={styles.badgeText}>IIT MADRAS · SAFER SPEEDS</Text>
      </View>
      <Text style={styles.title}>SafeRoute{'\n'}AI</Text>
      <Text style={styles.tagline}>
        Predict the Risk. Navigate Safer. Protect Every Journey.
      </Text>
      <Text style={styles.body}>
        Real-time hazard alerts, voice warnings, calibrated crash-severity priors, and offline caching built for Indian
        highways and rural roads.
      </Text>
      <TouchableOpacity style={styles.primaryBtn} onPress={() => router.push('/vehicle-select')}>
        <Text style={styles.primaryBtnText}>Choose Vehicle & Explore</Text>
      </TouchableOpacity>
      <TouchableOpacity style={styles.secondaryBtn} onPress={() => router.push('/(auth)/login')}>
        <Text style={styles.secondaryBtnText}>Sign In / Register</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.deepTeal, padding: 28, justifyContent: 'center' },
  badge: {
    alignSelf: 'flex-start',
    borderColor: COLORS.electricLime,
    borderWidth: 1,
    borderRadius: 99,
    paddingHorizontal: 12,
    paddingVertical: 4,
    marginBottom: 20,
  },
  badgeText: { color: COLORS.electricLime, fontSize: 11, fontWeight: '700', letterSpacing: 1 },
  title: { color: COLORS.warmOffwhite, fontSize: 48, fontWeight: '800', lineHeight: 52 },
  tagline: { color: COLORS.electricLime, fontSize: 18, fontWeight: '600', marginTop: 12 },
  body: { color: COLORS.icyBlue, fontSize: 15, lineHeight: 22, marginTop: 14, marginBottom: 32 },
  primaryBtn: {
    backgroundColor: COLORS.electricLime,
    paddingVertical: 16,
    borderRadius: 16,
    alignItems: 'center',
  },
  primaryBtnText: { color: COLORS.deepTeal, fontSize: 16, fontWeight: '800' },
  secondaryBtn: {
    marginTop: 12,
    borderWidth: 1,
    borderColor: COLORS.icyBlue,
    paddingVertical: 14,
    borderRadius: 16,
    alignItems: 'center',
  },
  secondaryBtnText: { color: COLORS.warmOffwhite, fontSize: 15, fontWeight: '600' },
});
