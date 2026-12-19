import { router } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { requestNavigationPermissions, startBackgroundUpdates, stopBackgroundUpdates } from '../src/services/locationTracker';
import { speakSafetyAlert } from '../src/services/voiceAlerts';
import { COLORS } from '../src/theme/tokens';

export default function ActiveNavigationScreen() {
  const [tracking, setTracking] = useState(false);
  const [muted, setMuted] = useState(false);
  const [status, setStatus] = useState('Ready — tap Start to request GPS permissions.');

  const toggleStart = async () => {
    if (!tracking) {
      const perms = await requestNavigationPermissions();
      if (!perms.foregroundGranted) {
        setStatus('Foreground GPS permission denied.');
        return;
      }
      if (perms.backgroundGranted) {
        await startBackgroundUpdates();
      }
      setTracking(true);
      setStatus(perms.backgroundGranted ? 'Live GPS + Background Monitoring Active' : 'Foreground GPS Active');
      speakSafetyAlert('nav_start', 'SafeRoute navigation started. Ride cautiously.', muted);
    } else {
      await stopBackgroundUpdates();
      setTracking(false);
      router.replace('/journey-summary');
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.kicker}>HIGH-CONTRAST ACTIVE NAVIGATION</Text>
      <View style={styles.advisory}>
        <Text style={styles.advisoryLabel}>CAUTIOUS SPEED ADVISORY (NON-STATUTORY)</Text>
        <Text style={styles.advisoryVal}>Observe Signs</Text>
        <Text style={styles.advisorySub}>Updates automatically when approaching sharp curves, rain, or verified hazards.</Text>
      </View>

      <View style={styles.statusBox}>
        <Text style={styles.statusText}>{status}</Text>
      </View>

      <TouchableOpacity style={styles.muteBtn} onPress={() => setMuted((m) => !m)}>
        <Text style={styles.muteText}>{muted ? 'Voice Alerts: MUTED' : 'Voice Alerts: ON (90s Cooldown)'}</Text>
      </TouchableOpacity>

      <TouchableOpacity style={styles.primaryBtn} onPress={toggleStart}>
        <Text style={styles.primaryBtnText}>{tracking ? 'End Journey & View Summary' : 'Start Live GPS Tracking'}</Text>
      </TouchableOpacity>

      <TouchableOpacity style={styles.backBtn} onPress={() => router.back()}>
        <Text style={styles.backText}>Back</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.deepTeal, padding: 24, justifyContent: 'center', gap: 16 },
  kicker: { color: COLORS.electricLime, fontSize: 12, fontWeight: '800', letterSpacing: 1 },
  advisory: { backgroundColor: '#19404A', borderRadius: 24, padding: 24, borderWidth: 2, borderColor: COLORS.electricLime },
  advisoryLabel: { color: COLORS.icyBlue, fontSize: 11, fontWeight: '700' },
  advisoryVal: { color: COLORS.electricLime, fontSize: 38, fontWeight: '800', marginTop: 6 },
  advisorySub: { color: COLORS.icyBlue, fontSize: 12, marginTop: 8, lineHeight: 18 },
  statusBox: { backgroundColor: '#0A2025', borderRadius: 14, padding: 14 },
  statusText: { color: COLORS.warmOffwhite, fontSize: 13 },
  muteBtn: { borderColor: COLORS.icyBlue, borderWidth: 1, borderRadius: 14, paddingVertical: 14, alignItems: 'center' },
  muteText: { color: COLORS.icyBlue, fontWeight: '700' },
  primaryBtn: { backgroundColor: COLORS.electricLime, paddingVertical: 18, borderRadius: 16, alignItems: 'center' },
  primaryBtnText: { color: COLORS.deepTeal, fontWeight: '800', fontSize: 16 },
  backBtn: { alignItems: 'center', padding: 8 },
  backText: { color: COLORS.icyBlue },
});
