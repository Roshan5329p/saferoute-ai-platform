import { Tabs } from 'expo-router';
import { COLORS } from '../../src/theme/tokens';

export default function TabsLayout() {
  return (
    <Tabs
      screenOptions={{
        headerStyle: { backgroundColor: COLORS.deepTeal },
        headerTintColor: COLORS.warmOffwhite,
        tabBarStyle: { backgroundColor: COLORS.deepTeal, borderTopColor: '#1E4A54' },
        tabBarActiveTintColor: COLORS.electricLime,
        tabBarInactiveTintColor: '#8FB2B8',
      }}
    >
      <Tabs.Screen name="home" options={{ title: 'Home' }} />
      <Tabs.Screen name="map" options={{ title: 'Risk Map' }} />
      <Tabs.Screen name="reports" options={{ title: 'Report' }} />
      <Tabs.Screen name="profile" options={{ title: 'Profile' }} />
    </Tabs>
  );
}
