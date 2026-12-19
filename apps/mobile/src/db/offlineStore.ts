import * as SQLite from 'expo-sqlite';

export interface QueuedMobileReport {
  clientReportUuid: string;
  category: string;
  lat: number;
  lon: number;
  severityHint: 'low' | 'medium' | 'high';
  description: string;
  createdAt: string;
}

let dbPromise: Promise<SQLite.SQLiteDatabase> | null = null;

async function getDb(): Promise<SQLite.SQLiteDatabase> {
  if (!dbPromise) {
    dbPromise = SQLite.openDatabaseAsync('saferoute_offline.db').then(async (db) => {
      await db.execAsync(`
        CREATE TABLE IF NOT EXISTS cached_kv (
          key TEXT PRIMARY KEY,
          payload TEXT NOT NULL,
          cached_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS outbox_reports (
          client_report_uuid TEXT PRIMARY KEY,
          category TEXT NOT NULL,
          lat REAL NOT NULL,
          lon REAL NOT NULL,
          severity_hint TEXT NOT NULL,
          description TEXT NOT NULL,
          created_at TEXT NOT NULL
        );
      `);
      return db;
    });
  }
  return dbPromise;
}

export async function cacheJson(key: string, payload: unknown): Promise<void> {
  const db = await getDb();
  await db.runAsync(
    'INSERT OR REPLACE INTO cached_kv (key, payload, cached_at) VALUES (?, ?, ?)',
    key,
    JSON.stringify(payload),
    new Date().toISOString(),
  );
}

export async function readCachedJson<T>(key: string): Promise<{ data: T; cachedAt: string } | null> {
  const db = await getDb();
  const row = await db.getFirstAsync<{ payload: string; cached_at: string }>(
    'SELECT payload, cached_at FROM cached_kv WHERE key = ?',
    key,
  );
  if (!row) return null;
  return { data: JSON.parse(row.payload) as T, cachedAt: row.cached_at };
}

export async function queueOfflineReport(report: QueuedMobileReport): Promise<void> {
  const db = await getDb();
  await db.runAsync(
    'INSERT OR IGNORE INTO outbox_reports (client_report_uuid, category, lat, lon, severity_hint, description, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
    report.clientReportUuid,
    report.category,
    report.lat,
    report.lon,
    report.severityHint,
    report.description,
    report.createdAt,
  );
}

export async function getQueuedReports(): Promise<QueuedMobileReport[]> {
  const db = await getDb();
  const rows = await db.getAllAsync<{
    client_report_uuid: string;
    category: string;
    lat: number;
    lon: number;
    severity_hint: 'low' | 'medium' | 'high';
    description: string;
    created_at: string;
  }>('SELECT * FROM outbox_reports ORDER BY created_at ASC');
  return rows.map((r) => ({
    clientReportUuid: r.client_report_uuid,
    category: r.category,
    lat: r.lat,
    lon: r.lon,
    severityHint: r.severity_hint,
    description: r.description,
    createdAt: r.created_at,
  }));
}

export async function deleteQueuedReport(uuid: string): Promise<void> {
  const db = await getDb();
  await db.runAsync('DELETE FROM outbox_reports WHERE client_report_uuid = ?', uuid);
}
