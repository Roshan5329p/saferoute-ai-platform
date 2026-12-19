import { router } from 'expo-router';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { setSelectedVehicle } from '../src/api/client';
import { COLORS, type VehicleCategory } from '../src/theme/tokens';

const OPTIONS: Array<{ id: VehicleCategory; title: string; desc: string }> = [
  { id: 'two_wheeler', title: 'Two-Wheeler', desc: 'Prioritizes potholes, gravel, oil spills, wet roads & sharp curves.' },
  { id: 'car', title: 'Car', desc: 'Focuses on visibility, flooding, junctions & sudden obstacles.' },
  { id: 'heavy_vehicle', title: 'Heavy Vehicle (Bus / Truck)', desc: 'Flags HGV restrictions, narrow stretches & curve speeds.' },
];

export default function VehicleSelectScreen() {
  return (
    <View style={styles.container}>
      <Text style={styles.heading}>Select Your Vehicle</Text>
      <Text style={styles.sub}>Risk profiles & voice warnings adapt to your vehicle class.</Text>
      {OPTIONS.map((o) => (
        <TouchableOpacity
          key={o.id}
          style={styles.card}
          onPress={() => {
            setSelectedVehicle(o.id);
            router.replace('/(tabs)/home');
          }}
        >
          <Text style={styles.cardTitle}>{o.title}</Text>
          <Text style={styles.cardDesc}>{o.desc}</Text>
        </TouchableOpacity>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.deepTeal, padding: 20, justifyContent: 'center' },
  heading: { color: COLORS.warmOffwhite, fontSize: 26, fontWeight: '800' },
  sub: { color: COLORS.icyBlue, marginTop: 4, marginBottom: 20 },
  card: { backgroundColor: '#19404A', borderRadius: 18, padding: 18, marginBottom: 12, borderWidth: 1, borderColor: '#2B5B66' },
  cardTitle: { color: COLORS.electricLime, fontSize: 18, fontWeight: '700' },
  cardDesc: { color: COLORS.icyBlue, marginTop: 4, fontSize: 13, lineHeight: 19 },
});
