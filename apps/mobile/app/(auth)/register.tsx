import { router } from 'expo-router';
import { useState } from 'react';
import { Alert, StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { apiRequest, setAuthToken } from '../../src/api/client';
import { COLORS } from '../../src/theme/tokens';

export default function RegisterScreen() {
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const handleRegister = async () => {
    try {
      const res = await apiRequest<{ access_token: string }>('/auth/register', {
        method: 'POST',
        body: JSON.stringify({ full_name: fullName, email, password, default_vehicle: 'two_wheeler' }),
      });
      setAuthToken(res.access_token);
      router.replace('/vehicle-select');
    } catch (e) {
      Alert.alert('Registration Failed', e instanceof Error ? e.message : 'Error creating account.');
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.heading}>Create Account</Text>
      <TextInput style={styles.input} placeholder="Full Name" placeholderTextColor="#7C989E" value={fullName} onChangeText={setFullName} />
      <TextInput style={styles.input} placeholder="Email" placeholderTextColor="#7C989E" autoCapitalize="none" value={email} onChangeText={setEmail} />
      <TextInput style={styles.input} placeholder="Password (min 8 chars)" placeholderTextColor="#7C989E" secureTextEntry value={password} onChangeText={setPassword} />
      <TouchableOpacity style={styles.btn} onPress={handleRegister}>
        <Text style={styles.btnText}>Register</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.deepTeal, padding: 24, justifyContent: 'center' },
  heading: { color: COLORS.warmOffwhite, fontSize: 28, fontWeight: '800', marginBottom: 20 },
  input: { backgroundColor: '#19404A', color: COLORS.warmOffwhite, padding: 14, borderRadius: 12, marginBottom: 12 },
  btn: { backgroundColor: COLORS.electricLime, paddingVertical: 15, borderRadius: 14, alignItems: 'center', marginTop: 8 },
  btnText: { color: COLORS.deepTeal, fontWeight: '800', fontSize: 16 },
});
