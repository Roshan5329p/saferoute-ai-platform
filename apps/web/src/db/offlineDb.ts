import Dexie, { type EntityTable } from 'dexie';
import type { HazardItem, RoutePlanResponse, SegmentGeoJSON, SegmentProfile } from '../types/api';

export interface CachedSegmentsEntry {
  key: string;
  data: SegmentGeoJSON;
  cachedAt: string;
}

export interface CachedProfileEntry {
  segmentId: string;
  vehicle: string;
  data: SegmentProfile;
  cachedAt: string;
}

export interface CachedRouteEntry {
  id: string;
  originLabel: string;
  destLabel: string;
  vehicleCategory: string;
  data: RoutePlanResponse;
  cachedAt: string;
}

export interface CachedHazardsEntry {
  key: string;
  data: HazardItem[];
  cachedAt: string;
}

export interface OutboxReport {
  clientReportUuid: string;
  category: string;
  lat: number;
  lon: number;
  severity_hint: 'low' | 'medium' | 'high';
  description: string;
  createdAt: string;
  syncStatus: 'queued' | 'syncing' | 'failed';
  lastError?: string;
}

class SafeRouteOfflineDB extends Dexie {
  cachedSegments!: EntityTable<CachedSegmentsEntry, 'key'>;
  cachedProfiles!: EntityTable<CachedProfileEntry, 'segmentId'>;
  cachedRoutes!: EntityTable<CachedRouteEntry, 'id'>;
  cachedHazards!: EntityTable<CachedHazardsEntry, 'key'>;
  outboxReports!: EntityTable<OutboxReport, 'clientReportUuid'>;

  constructor() {
    super('saferoute_ai_offline_v1');
    this.version(1).stores({
      cachedSegments: 'key, cachedAt',
      cachedProfiles: 'segmentId, vehicle, cachedAt',
      cachedRoutes: 'id, vehicleCategory, cachedAt',
      cachedHazards: 'key, cachedAt',
      outboxReports: 'clientReportUuid, syncStatus, createdAt',
    });
  }
}

export const offlineDb = new SafeRouteOfflineDB();
