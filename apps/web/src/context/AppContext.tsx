import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiFetch, API_BASE_URL, clearStoredTokens, getStoredToken, setStoredTokens } from '../api/client';
import { offlineDb } from '../db/offlineDb';
import type { User, VehicleCategory } from '../types/api';

interface AppContextValue {
  user: User | null;
  authLoading: boolean;
  vehicle: VehicleCategory;
  setVehicle: (v: VehicleCategory) => void;
  isOnline: boolean;
  backendStatus: 'checking' | 'connected' | 'unreachable';
  outboxCount: number;
  lastHealthCheck: string | null;
  login: (email: string, password: string) => Promise<User>;
  register: (email: string, password: string, fullName: string, defaultVehicle: VehicleCategory) => Promise<User>;
  logout: () => void;
  syncOutboxNow: () => Promise<number>;
  refreshOutboxCount: () => Promise<void>;
  checkBackend: () => Promise<void>;
}

const AppContext = createContext<AppContextValue | null>(null);

const VEHICLE_STORAGE_KEY = 'saferoute_selected_vehicle';

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [vehicle, setVehicleState] = useState<VehicleCategory>(() => {
    try {
      const saved = localStorage.getItem(VEHICLE_STORAGE_KEY);
      if (saved === 'two_wheeler' || saved === 'car' || saved === 'heavy_vehicle') return saved;
    } catch {
      // ignore
    }
    return 'two_wheeler';
  });
  const [isOnline, setIsOnline] = useState<boolean>(navigator.onLine);
  const [backendStatus, setBackendStatus] = useState<'checking' | 'connected' | 'unreachable'>('checking');
  const [outboxCount, setOutboxCount] = useState<number>(0);
  const [lastHealthCheck, setLastHealthCheck] = useState<string | null>(null);

  const setVehicle = useCallback((v: VehicleCategory) => {
    setVehicleState(v);
    try {
      localStorage.setItem(VEHICLE_STORAGE_KEY, v);
    } catch {
      // ignore
    }
  }, []);

  const refreshOutboxCount = useCallback(async () => {
    try {
      const cnt = await offlineDb.outboxReports.count();
      setOutboxCount(cnt);
    } catch {
      setOutboxCount(0);
    }
  }, []);

  const checkBackend = useCallback(async () => {
    if (!API_BASE_URL) {
      setBackendStatus('unreachable');
      return;
    }
    try {
      await apiFetch('/health', { timeoutMs: 7000 });
      setBackendStatus('connected');
      setLastHealthCheck(new Date().toISOString());
    } catch {
      setBackendStatus('unreachable');
    }
  }, []);

  const syncOutboxNow = useCallback(async (): Promise<number> => {
    if (!navigator.onLine || !getStoredToken()) return 0;
    const queued = await offlineDb.outboxReports.toArray();
    let synced = 0;
    for (const item of queued) {
      try {
        await offlineDb.outboxReports.update(item.clientReportUuid, { syncStatus: 'syncing' });
        await apiFetch('/reports', {
          method: 'POST',
          body: JSON.stringify({
            category: item.category,
            lat: item.lat,
            lon: item.lon,
            severity_hint: item.severity_hint,
            description: item.description,
            client_report_uuid: item.clientReportUuid,
          }),
        });
        await offlineDb.outboxReports.delete(item.clientReportUuid);
        synced += 1;
      } catch (err) {
        await offlineDb.outboxReports.update(item.clientReportUuid, {
          syncStatus: 'failed',
          lastError: err instanceof Error ? err.message : 'Sync failed',
        });
      }
    }
    await refreshOutboxCount();
    return synced;
  }, [refreshOutboxCount]);

  useEffect(() => {
    const onOnline = () => {
      setIsOnline(true);
      void checkBackend();
      void syncOutboxNow();
    };
    const onOffline = () => {
      setIsOnline(false);
      setBackendStatus('unreachable');
    };
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, [checkBackend, syncOutboxNow]);

  useEffect(() => {
    void checkBackend();
    void refreshOutboxCount();

    const token = getStoredToken();
    if (!token) {
      setAuthLoading(false);
      return;
    }
    apiFetch<User>('/auth/me')
      .then((u) => setUser(u))
      .catch(() => {
        // Keep session gracefully if offline; clear on 401
      })
      .finally(() => setAuthLoading(false));
  }, [checkBackend, refreshOutboxCount]);

  const login = useCallback(async (email: string, password: string): Promise<User> => {
    const res = await apiFetch<{ access_token: string; refresh_token: string; user: User }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    setStoredTokens(res.access_token, res.refresh_token);
    setUser(res.user);
    void syncOutboxNow();
    return res.user;
  }, [syncOutboxNow]);

  const register = useCallback(
    async (email: string, password: string, fullName: string, defaultVehicle: VehicleCategory): Promise<User> => {
      const res = await apiFetch<{ access_token: string; refresh_token: string; user: User }>('/auth/register', {
        method: 'POST',
        body: JSON.stringify({ email, password, full_name: fullName, default_vehicle: defaultVehicle }),
      });
      setStoredTokens(res.access_token, res.refresh_token);
      setUser(res.user);
      setVehicle(defaultVehicle);
      return res.user;
    },
    [setVehicle],
  );

  const logout = useCallback(() => {
    clearStoredTokens();
    setUser(null);
  }, []);

  return (
    <AppContext.Provider
      value={{
        user,
        authLoading,
        vehicle,
        setVehicle,
        isOnline,
        backendStatus,
        outboxCount,
        lastHealthCheck,
        login,
        register,
        logout,
        syncOutboxNow,
        refreshOutboxCount,
        checkBackend,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used inside AppProvider');
  return ctx;
}
