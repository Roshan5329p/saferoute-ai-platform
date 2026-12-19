import { router } from 'expo-router';
import { useState } from 'react';
import { Alert, StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { apiRequest, setAuthToken } from '../../src/api/client';
import { COLORS } from '../../src/theme/tokens';

export default function LoginScreen() {
  const [email, setEmail] = useState('user@saferoute.ai');
  const [password, setPassword] = useState('SafeRouteUser123!');
  const [busy, setBusy] = useState(false);

  const handleLogin = async () => {
    setBusy(true);
    try {
      const res = await apiRequest<{ access_token: string }>('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      });
      setAuthToken(res.access_token);
      router.replace('/(tabs)/home');
    } catch (e) {
      Alert.alert('Sign-In Failed', e instanceof Error ? e.message : 'Unable to reach backend.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.heading}>Welcome back</Text>
      <Text style={styles.sub}>Shared SafeRoute AI account for Web & Mobile.</Text>
      <TextInput
        style={styles.input}
        value={email}
        onChangeText={setEmail}
        autoCapitalize="none"
        keyboardType="email-address"
        placeholder="Email"
        placeholderTextColor="#7C989E"
      />
      <TextInput
        style={styles.input}
        value={password}
        onChangeText={setPassword}
        secureTextEntry
        placeholder="Password"
        placeholderTextColor="#7C989E"
      />
      <TouchableOpacity style={styles.btn} onPress={handleLogin} disabled={busy}>
        <Text style={styles.btnText}>{busy ? 'Signing In...' : 'Sign In'}</Text>
      </TouchableOpacity>
      <TouchableOpacity onPress={() => router.push('/(auth)/register')} style={styles.link}>
        <Text style={styles.linkText}>New user? Create an account</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.deepTeal, padding: 24, justifyContent: 'center' },
  heading: { color: COLORS.warmOffwhite, fontSize: 28, fontWeight: '800' },
  sub: { color: COLORS.icyBlue, marginTop: 6, marginBottom: 24 },
  input: {
    backgroundColor: '#19404A',
    color: COLORS.warmOffwhite,
    paddingHorizontal: 14,
    paddingVertical: 14,
    borderRadius: 12,
    marginBottom: 12,
  },
  btn: { backgroundColor: COLORS.electricLime, paddingVertical: 15, borderRadius: 14, alignItems: 'center', marginTop: 6 },
  btnText: { color: COLORS.deepTeal, fontWeight: '800', fontSize: 16 },
  link: { marginTop: 18, alignItems: 'center' },
  linkText: { color: COLORS.icyBlue, textDecorationLine: 'underline' },
});
