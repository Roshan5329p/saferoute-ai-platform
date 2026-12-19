export const API_BASE_URL =
  process.env.EXPO_PUBLIC_API_BASE_URL?.replace(/\/+$/, '') || 'http://10.0.2.2:8000';

let memToken: string | null = null;
let memVehicle: 'two_wheeler' | 'car' | 'heavy_vehicle' = 'two_wheeler';

export function setAuthToken(token: string | null): void {
  memToken = token;
}

export function getAuthToken(): string | null {
  return memToken;
}

export function setSelectedVehicle(v: 'two_wheeler' | 'car' | 'heavy_vehicle'): void {
  memVehicle = v;
}

export function getSelectedVehicle(): 'two_wheeler' | 'car' | 'heavy_vehicle' {
  return memVehicle;
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((init.headers as Record<string, string>) || {}),
  };
  if (memToken) {
    headers.Authorization = `Bearer ${memToken}`;
  }
  const res = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });
  if (!res.ok) {
    let msg = `API error (${res.status})`;
    try {
      const body = await res.json();
      msg = body.detail || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}
