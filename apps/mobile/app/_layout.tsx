import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { COLORS } from '../src/theme/tokens';

export default function RootLayout() {
  return (
    <>
      <StatusBar style="light" backgroundColor={COLORS.deepTeal} />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: COLORS.deepTeal },
          headerTintColor: COLORS.warmOffwhite,
          headerTitleStyle: { fontWeight: '700' },
          contentStyle: { backgroundColor: COLORS.deepTeal },
        }}
      >
        <Stack.Screen name="index" options={{ headerShown: false }} />
        <Stack.Screen name="(auth)/login" options={{ title: 'Sign In' }} />
        <Stack.Screen name="(auth)/register" options={{ title: 'Create Account' }} />
        <Stack.Screen name="vehicle-select" options={{ title: 'Select Vehicle' }} />
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen name="segment/[id]" options={{ title: 'Road Safety Profile' }} />
        <Stack.Screen name="navigate" options={{ headerShown: false }} />
        <Stack.Screen name="journey-summary" options={{ title: 'Journey Summary' }} />
      </Stack>
    </>
  );
}
