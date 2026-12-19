import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import MapView, { Polyline } from 'react-native-maps';
import { apiRequest, getSelectedVehicle } from '../../src/api/client';
import { cacheJson, readCachedJson } from '../../src/db/offlineStore';
import { COLORS, riskColor, type RiskCategory } from '../../src/theme/tokens';

interface SegFeature {
  id: string;
  geometry: { coordinates: number[][] };
  properties: {
    segment_id: string;
    road_name: string;
    risk_category: RiskCategory;
  };
}

export default function RiskMapScreen() {
  const vehicle = getSelectedVehicle();
  const [features, setFeatures] = useState<SegFeature[]>([]);
  const [selected, setSelected] = useState<SegFeature | null>(null);

  useEffect(() => {
    apiRequest<{ features: SegFeature[] }>(`/segments?vehicle=${vehicle}&include_live_weather=false`)
      .then((fc) => {
        setFeatures(fc.features);
        void cacheJson(`segments_${vehicle}`, fc.features);
      })
      .catch(async () => {
        const c = await readCachedJson<SegFeature[]>(`segments_${vehicle}`);
        if (c) setFeatures(c.data);
      });
  }, [vehicle]);

  return (
    <View style={styles.container}>
      <MapView
        style={styles.map}
        initialRegion={{
          latitude: 12.88,
          longitude: 80.22,
          latitudeDelta: 0.35,
          longitudeDelta: 0.35,
        }}
      >
        {features.map((f) => (
          <Polyline
            key={f.id}
            coordinates={f.geometry.coordinates.map(([lon, lat]) => ({ latitude: lat, longitude: lon }))}
            strokeColor={riskColor(f.properties.risk_category)}
            strokeWidth={5}
            tappable
            onPress={() => setSelected(f)}
          />
        ))}
      </MapView>

      {selected && (
        <View style={styles.sheet}>
          <Text style={styles.sheetTitle}>{selected.properties.road_name}</Text>
          <Text style={[styles.riskText, { color: riskColor(selected.properties.risk_category) }]}>
            {selected.properties.risk_category.toUpperCase()} RISK
          </Text>
          <TouchableOpacity
            style={styles.btn}
            onPress={() => router.push(`/segment/${selected.properties.segment_id}`)}
          >
            <Text style={styles.btnText}>View Full Safety Profile</Text>
          </TouchableOpacity>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1 },
  map: { flex: 1 },
  sheet: {
    position: 'absolute',
    left: 14,
    right: 14,
    bottom: 14,
    backgroundColor: COLORS.deepTeal,
    borderRadius: 18,
    padding: 16,
  },
  sheetTitle: { color: COLORS.warmOffwhite, fontSize: 16, fontWeight: '700' },
  riskText: { fontSize: 12, fontWeight: '800', marginTop: 4 },
  btn: { backgroundColor: COLORS.electricLime, marginTop: 10, paddingVertical: 11, borderRadius: 10, alignItems: 'center' },
  btnText: { color: COLORS.deepTeal, fontWeight: '800' },
});
