import * as Speech from 'expo-speech';

const COOLDOWN_MS = 90_000; // 90s per alert key to prevent audio spam while riding
const lastSpokenByKey = new Map<string, number>();

export function speakSafetyAlert(cooldownKey: string, message: string, muted = false): boolean {
  if (muted) return false;
  const now = Date.now();
  const last = lastSpokenByKey.get(cooldownKey) ?? 0;
  if (now - last < COOLDOWN_MS) {
    return false;
  }
  lastSpokenByKey.set(cooldownKey, now);
  Speech.speak(message, {
    language: 'en-IN',
    rate: 0.96,
    pitch: 1.0,
  });
  return true;
}

export function resetAlertCooldowns(): void {
  lastSpokenByKey.clear();
}
