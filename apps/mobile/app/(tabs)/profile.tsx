import { router } from 'expo-router';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { getSelectedVehicle, setAuthToken } from '../../src/api/client';
import { requestNavigationPermissions } from '../../src/services/locationTracker';
import { COLORS } from '../../src/theme/tokens';

export default function ProfileScreen() {
  return (
    <View style={styles.container}>
      <Text style={styles.title}>Profile & Settings</Text>
      <Text style={styles.sub}>Vehicle: {getSelectedVehicle().replace('_', ' ')}</Text>

      <TouchableOpacity
        style={styles.cardBtn}
        onPress={async () => {
          const p = await requestNavigationPermissions();
          void p;
        }}
      >
        <Text style={styles.cardText}>Request Foreground + Background GPS Permissions</Text>
      </TouchableOpacity>
      <TouchableOpacity style={styles.cardBtn} onPress={() => router.push('/vehicle-select')}>
        <Text style={styles.cardText}>Change Vehicle Category</Text>
      </TouchableOpacity>
      <TouchableOpacity
        style={[styles.cardBtn, { backgroundColor: '#7F1D1D' }]}
        onPress={() => {
          setAuthToken(null);
          router.replace('/');
        }}
      >
        <Text style={styles.cardText}>Sign Out</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.deepTeal, padding: 20, gap: 12 },
  title: { color: COLORS.warmOffwhite, fontSize: 26, fontWeight: '800' },
  sub: { color: COLORS.electricLime, fontWeight: '600', marginBottom: 8 },
  cardBtn: { backgroundColor: '#19404A', padding: 16, borderRadius: 14 },
  cardText: { color: COLORS.warmOffwhite, fontWeight: '600' },
});
