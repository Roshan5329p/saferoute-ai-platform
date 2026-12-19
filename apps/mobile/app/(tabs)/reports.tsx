import { useState } from 'react';
import { Alert, ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { apiRequest } from '../../src/api/client';
import { deleteQueuedReport, getQueuedReports, queueOfflineReport } from '../../src/db/offlineStore';
import { COLORS } from '../../src/theme/tokens';

export default function ReportsScreen() {
  const [category, setCategory] = useState('pothole');
  const [description, setDescription] = useState('');
  const [queuedCount, setQueuedCount] = useState(0);

  const submit = async () => {
    const uuid = `mob-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    const payload = {
      category,
      lat: 12.9822,
      lon: 80.261,
      severity_hint: 'medium' as const,
      description,
      client_report_uuid: uuid,
    };
    try {
      await apiRequest('/reports', { method: 'POST', body: JSON.stringify(payload) });
      setDescription('');
      Alert.alert('Submitted', 'Report submitted as Pending (Unverified) for authority review.');
    } catch {
      await queueOfflineReport({
        clientReportUuid: uuid,
        category,
        lat: payload.lat,
        lon: payload.lon,
        severityHint: payload.severity_hint,
        description,
        createdAt: new Date().toISOString(),
      });
      setDescription('');
      setQueuedCount((await getQueuedReports()).length);
      Alert.alert('Queued Offline', 'Saved locally in SQLite and will sync when connectivity returns.');
    }
  };

  const syncAll = async () => {
    const list = await getQueuedReports();
    let synced = 0;
    for (const item of list) {
      try {
        await apiRequest('/reports', {
          method: 'POST',
          body: JSON.stringify({
            category: item.category,
            lat: item.lat,
            lon: item.lon,
            severity_hint: item.severityHint,
            description: item.description,
            client_report_uuid: item.clientReportUuid,
          }),
        });
        await deleteQueuedReport(item.clientReportUuid);
        synced += 1;
      } catch {
        break;
      }
    }
    setQueuedCount((await getQueuedReports()).length);
    Alert.alert('Sync Complete', `${synced} report(s) synced.`);
  };

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      <View style={styles.warn}>
        <Text style={styles.warnText}>Report hazards ONLY when safely stopped off the road.</Text>
      </View>
      <Text style={styles.label}>Category (e.g., pothole, loose_gravel, waterlogging, oil_spill)</Text>
      <TextInput style={styles.input} value={category} onChangeText={setCategory} />
      <Text style={styles.label}>Description</Text>
      <TextInput style={[styles.input, { height: 90 }]} multiline value={description} onChangeText={setDescription} />
      <TouchableOpacity style={styles.btn} onPress={submit}>
        <Text style={styles.btnText}>Submit Hazard Report</Text>
      </TouchableOpacity>
      <TouchableOpacity style={styles.syncBtn} onPress={syncAll}>
        <Text style={styles.syncText}>Sync Offline Queue ({queuedCount})</Text>
      </TouchableOpacity>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.deepTeal },
  content: { padding: 20, gap: 12 },
  warn: { backgroundColor: '#78350F', borderRadius: 12, padding: 12 },
  warnText: { color: '#FEF3C7', fontWeight: '700', fontSize: 13 },
  label: { color: COLORS.icyBlue, fontSize: 12, fontWeight: '600' },
  input: { backgroundColor: '#19404A', color: COLORS.warmOffwhite, padding: 12, borderRadius: 12 },
  btn: { backgroundColor: COLORS.electricLime, paddingVertical: 15, borderRadius: 14, alignItems: 'center' },
  btnText: { color: COLORS.deepTeal, fontWeight: '800', fontSize: 15 },
  syncBtn: { backgroundColor: '#19404A', paddingVertical: 13, borderRadius: 14, alignItems: 'center' },
  syncText: { color: COLORS.icyBlue, fontWeight: '600' },
});
