import * as SecureStore from 'expo-secure-store';
import * as Calendar from 'expo-calendar/legacy';
import { Platform } from 'react-native';

import type { DatingDatePlan } from '@/src/api/provider';
import { assertDatePlanCalendarActive, buildDatePlanCalendarEvent, CalendarPermissionError, markDatePlanCalendarInactive, mergeCalendarCleanupQueue, getTerminalDatePlanIds, processCalendarCleanupQueue, persistCalendarEventMapping, resolveCalendarEventMapping, withCalendarSyncLock } from './calendar-event';

const EVENT_KEY_PREFIX = 'nexora.dating.date-plan-calendar.';
const INACTIVE_KEY_PREFIX = 'nexora.dating.date-plan-calendar.inactive.';
const CLEANUP_QUEUE_KEY = 'nexora.dating.date-plan-calendar.cleanup-queue';
let cleanupQueueOperation: Promise<unknown> = Promise.resolve();

function withCleanupQueueLock<T>(operation: () => Promise<T>): Promise<T> {
  const pending = cleanupQueueOperation.then(operation, operation);
  cleanupQueueOperation = pending.then(() => undefined, () => undefined);
  return pending;
}

async function readCleanupQueue(): Promise<string[]> {
  const raw = await SecureStore.getItemAsync(CLEANUP_QUEUE_KEY);
  if (!raw) return [];
  const parsed: unknown = JSON.parse(raw);
  if (!Array.isArray(parsed) || parsed.some((id) => typeof id !== 'string')) {
    throw new Error('Antrean pembersihan kalender tersimpan dalam format yang tidak valid.');
  }
  return [...new Set(parsed)];
}

async function writeCleanupQueue(ids: string[]): Promise<void> {
  if (ids.length === 0) {
    await SecureStore.deleteItemAsync(CLEANUP_QUEUE_KEY);
    return;
  }
  await SecureStore.setItemAsync(CLEANUP_QUEUE_KEY, JSON.stringify(ids));
}

/** Drain only IDs already persisted in the durable queue. Must run under its lock. */
async function drainPersistedCalendarCleanupQueue(pending: string[]): Promise<string[]> {
  return processCalendarCleanupQueue(
    pending,
    markDatePlanCalendarInactivePersisted,
    removeDatePlanFromDeviceCalendar,
    writeCleanupQueue,
  );
}

/** Persist cleanup intent before touching the device calendar, then drain it safely. */
export function reconcileDatePlanCalendarCleanup(
  plans: ReadonlyArray<{ id: string; status: string }>,
): Promise<string[]> {
  return withCleanupQueueLock(async () => {
    const pending = mergeCalendarCleanupQueue(await readCleanupQueue(), getTerminalDatePlanIds(plans));
    await writeCleanupQueue(pending);
    return drainPersistedCalendarCleanupQueue(pending);
  });
}

/**
 * Enqueue a lifecycle mutation immediately after the server confirms cancel/complete.
 * The in-memory guard is synchronous; durable intent is stored before event deletion.
 */
export function enqueueDatePlanCalendarCleanup(planId: string): Promise<string[]> {
  markDatePlanCalendarInactive(planId);
  return withCleanupQueueLock(async () => {
    const pending = mergeCalendarCleanupQueue(await readCleanupQueue(), [planId]);
    await writeCleanupQueue(pending);
    await markDatePlanCalendarInactivePersisted(planId);
    return drainPersistedCalendarCleanupQueue(pending);
  });
}

function inactiveStorageKey(planId: string): string {
  return INACTIVE_KEY_PREFIX + planId;
}

/** Persist terminal lifecycle state so stale callbacks remain blocked after app restart. */
export async function markDatePlanCalendarInactivePersisted(planId: string): Promise<void> {
  markDatePlanCalendarInactive(planId);
  await SecureStore.setItemAsync(inactiveStorageKey(planId), '1');
}

async function assertDatePlanCalendarActivePersisted(planId: string): Promise<void> {
  if (await SecureStore.getItemAsync(inactiveStorageKey(planId))) {
    throw new Error('Rencana ini sudah dibatalkan atau diselesaikan. Sinkronisasi kalender tidak dilanjutkan.');
  }
  assertDatePlanCalendarActive(planId);
}

export type DatePlanCalendarSyncResult = {
  action: 'created' | 'updated';
  eventId: string;
};

function eventStorageKey(planId: string): string {
  return EVENT_KEY_PREFIX + planId;
}

function assertAcceptedPlan(plan: DatingDatePlan): void {
  if (plan.status !== 'accepted') {
    throw new Error('Hanya rencana kencan yang sudah disepakati bersama yang dapat disinkronkan ke kalender.');
  }
}

async function ensureCalendarPermission(): Promise<void> {
  const current = await Calendar.getCalendarPermissionsAsync();
  const permission = current.granted
    ? current
    : current.canAskAgain
      ? await Calendar.requestCalendarPermissionsAsync()
      : current;

  if (!permission.granted) {
    throw new CalendarPermissionError(
      'Izin kalender belum diberikan. Aktifkan akses kalender untuk Nexora Dating melalui pengaturan perangkat, lalu coba lagi.'
    );
  }
}

async function performDatePlanCalendarSync(
  plan: DatingDatePlan
): Promise<DatePlanCalendarSyncResult> {
  if (Platform.OS === 'web') {
    throw new Error('Penambahan ke kalender perangkat tersedia di aplikasi Android dan iOS.');
  }

  assertAcceptedPlan(plan);
  await ensureCalendarPermission();

  const calendars = await Calendar.getCalendarsAsync(
    Platform.OS === 'ios' ? Calendar.EntityTypes.EVENT : undefined
  );
  const targetCalendar =
    calendars.find((calendar) => calendar.allowsModifications && calendar.isPrimary) ??
    calendars.find((calendar) => calendar.allowsModifications);

  if (!targetCalendar) {
    throw new Error(
      'Tidak ditemukan kalender yang dapat ditulis. Tambahkan atau aktifkan kalender utama di perangkat, lalu coba lagi.'
    );
  }

  const eventDetails = buildDatePlanCalendarEvent(plan);
  const storageKey = eventStorageKey(plan.id);
  const existingEventId = await SecureStore.getItemAsync(storageKey);

  if (existingEventId) {
    const existingEvent = await resolveCalendarEventMapping(
      existingEventId,
      (id) => Calendar.getEventAsync(id),
      () => SecureStore.deleteItemAsync(storageKey),
    );
    if (existingEvent) {
      await Calendar.updateEventAsync(existingEventId, eventDetails);
      return { action: 'updated', eventId: existingEventId };
    }
    // A confirmed missing event has had its stale mapping cleared above.
  }

  const eventId = await Calendar.createEventAsync(targetCalendar.id, eventDetails);
  await persistCalendarEventMapping(
    eventId,
    () => SecureStore.setItemAsync(storageKey, eventId),
    () => Calendar.deleteEventAsync(eventId),
  );
  return { action: 'created', eventId };
}


export function syncDatePlanToDeviceCalendar(
  plan: DatingDatePlan
): Promise<DatePlanCalendarSyncResult> {
  return withCalendarSyncLock(plan.id, () => {
    return assertDatePlanCalendarActivePersisted(plan.id).then(() => performDatePlanCalendarSync(plan));
  });
}


async function performExistingDatePlanCalendarEventUpdate(
  plan: DatingDatePlan
): Promise<'updated' | 'missing' | 'stale'> {
  if (Platform.OS === 'web') return 'missing';
  assertAcceptedPlan(plan);

  const storageKey = eventStorageKey(plan.id);
  const existingEventId = await SecureStore.getItemAsync(storageKey);
  if (!existingEventId) return 'missing';

  await ensureCalendarPermission();

  // Expo Calendar resolves a deleted event to null. Unexpected API errors are
  // allowed to propagate so callers do not create a duplicate calendar event.
  const existingEvent = await resolveCalendarEventMapping(
    existingEventId,
    (id) => Calendar.getEventAsync(id),
    () => SecureStore.deleteItemAsync(storageKey),
  );
  if (!existingEvent) return 'stale';

  await Calendar.updateEventAsync(existingEventId, buildDatePlanCalendarEvent(plan));
  return 'updated';
}

export function updateExistingDatePlanCalendarEvent(
  plan: DatingDatePlan
): Promise<'updated' | 'missing' | 'stale'> {
  return withCalendarSyncLock(plan.id, () => {
    return assertDatePlanCalendarActivePersisted(plan.id).then(() => performExistingDatePlanCalendarEventUpdate(plan));
  });
}


async function performDatePlanCalendarRemoval(
  planId: string
): Promise<boolean> {
  if (Platform.OS === 'web') return false;

  const storageKey = eventStorageKey(planId);
  const existingEventId = await SecureStore.getItemAsync(storageKey);
  if (!existingEventId) return false;

  await ensureCalendarPermission();

  const existingEvent = await resolveCalendarEventMapping(
    existingEventId,
    (id) => Calendar.getEventAsync(id),
    () => SecureStore.deleteItemAsync(storageKey),
  );
  if (!existingEvent) return false;

  await Calendar.deleteEventAsync(existingEventId);
  await SecureStore.deleteItemAsync(storageKey);
  return true;
}


export function removeDatePlanFromDeviceCalendar(
  planId: string
): Promise<boolean> {
  return withCalendarSyncLock(planId, () => performDatePlanCalendarRemoval(planId));
}
