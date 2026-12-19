import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { apiRequest, getSelectedVehicle } from '../../src/api/client';
import { cacheJson, readCachedJson } from '../../src/db/offlineStore';
import { COLORS } from '../../src/theme/tokens';

export default function HomeScreen() {
  const vehicle = getSelectedVehicle();
  const [weather, setWeather] = useState<{ temp_c?: number; rain_mm?: number; status?: string } | null>(null);
  const [cachedNote, setCachedNote] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<{ temp_c?: number; rain_mm?: number; status?: string }>('/context/weather?lat=12.9915&lon=80.2337')
      .then((d) => {
        setWeather(d);
        void cacheJson('home_weather', d);
      })
      .catch(async () => {
        const c = await readCachedJson<{ temp_c?: number; rain_mm?: number; status?: string }>('home_weather');
        if (c) {
          setWeather(c.data);
          setCachedNote(`Cached ${new Date(c.cachedAt).toLocaleTimeString()}`);
        }
      });
  }, []);

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      <Text style={styles.kicker}>ACTIVE VEHICLE · {vehicle.replace('_', ' ').toUpperCase()}</Text>
      <Text style={styles.heading}>Ready for a safer journey?</Text>

      <View style={styles.card}>
        <Text style={styles.cardLabel}>LIVE WEATHER (OPEN-METEO)</Text>
        <Text style={styles.cardVal}>
          {weather?.status === 'available' ? `${weather.temp_c ?? '—'}°C · Rain ${weather.rain_mm ?? 0} mm` : 'Unavailable'}
        </Text>
        {cachedNote && <Text style={styles.cached}>{cachedNote}</Text>}
      </View>

      <TouchableOpacity style={styles.primaryBtn} onPress={() => router.push('/navigate')}>
        <Text style={styles.primaryBtnText}>Start Active Navigation & Voice Alerts</Text>
      </TouchableOpacity>
      <TouchableOpacity style={styles.secondaryBtn} onPress={() => router.push('/(tabs)/map')}>
        <Text style={styles.secondaryBtnText}>Open Risk Map & Route Comparison</Text>
      </TouchableOpacity>
      <TouchableOpacity style={styles.secondaryBtn} onPress={() => router.push('/(tabs)/reports')}>
        <Text style={styles.secondaryBtnText}>Report Hazard (When Safely Stopped)</Text>
      </TouchableOpacity>
      <TouchableOpacity style={styles.secondaryBtn} onPress={() => router.push('/vehicle-select')}>
        <Text style={styles.secondaryBtnText}>Switch Vehicle Category</Text>
      </TouchableOpacity>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.deepTeal },
  content: { padding: 20, gap: 12 },
  kicker: { color: COLORS.electricLime, fontSize: 11, fontWeight: '700', letterSpacing: 1 },
  heading: { color: COLORS.warmOffwhite, fontSize: 28, fontWeight: '800', marginBottom: 8 },
  card: { backgroundColor: '#19404A', borderRadius: 16, padding: 16, marginBottom: 8 },
  cardLabel: { color: COLORS.icyBlue, fontSize: 11, fontWeight: '600' },
  cardVal: { color: COLORS.warmOffwhite, fontSize: 20, fontWeight: '700', marginTop: 4 },
  cached: { color: COLORS.electricLime, fontSize: 11, marginTop: 4 },
  primaryBtn: { backgroundColor: COLORS.electricLime, paddingVertical: 16, borderRadius: 14, alignItems: 'center' },
  primaryBtnText: { color: COLORS.deepTeal, fontWeight: '800', fontSize: 15 },
  secondaryBtn: { backgroundColor: '#19404A', paddingVertical: 14, borderRadius: 14, alignItems: 'center' },
  secondaryBtnText: { color: COLORS.warmOffwhite, fontWeight: '600', fontSize: 14 },
});
