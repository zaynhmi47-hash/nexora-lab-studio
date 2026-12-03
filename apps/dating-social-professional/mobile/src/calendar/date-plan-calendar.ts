import * as SecureStore from 'expo-secure-store';
import * as Calendar from 'expo-calendar/legacy';
import { Platform } from 'react-native';

import type { DatingDatePlan } from '@/src/api/provider';
import { buildDatePlanCalendarEvent } from './calendar-event';

const EVENT_KEY_PREFIX = 'nexora.dating.date-plan-calendar.';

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
    throw new Error(
      'Izin kalender belum diberikan. Aktifkan akses kalender untuk Nexora Dating melalui pengaturan perangkat, lalu coba lagi.'
    );
  }
}

export async function syncDatePlanToDeviceCalendar(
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
    let existingEventAvailable = false;
    try {
      await Calendar.getEventAsync(existingEventId);
      existingEventAvailable = true;
    } catch {
      await SecureStore.deleteItemAsync(storageKey);
    }

    if (existingEventAvailable) {
      await Calendar.updateEventAsync(existingEventId, eventDetails);
      return { action: 'updated', eventId: existingEventId };
    }
  }

  const eventId = await Calendar.createEventAsync(targetCalendar.id, eventDetails);
  try {
    await SecureStore.setItemAsync(storageKey, eventId);
  } catch (error) {
    // Avoid leaving an untracked duplicate event if local ID persistence fails.
    await Calendar.deleteEventAsync(eventId).catch(() => undefined);
    throw error;
  }
  return { action: 'created', eventId };
}


export async function updateExistingDatePlanCalendarEvent(
  plan: DatingDatePlan
): Promise<boolean> {
  if (Platform.OS === 'web') return false;
  assertAcceptedPlan(plan);

  const storageKey = eventStorageKey(plan.id);
  const existingEventId = await SecureStore.getItemAsync(storageKey);
  if (!existingEventId) return false;

  await ensureCalendarPermission();

  try {
    await Calendar.getEventAsync(existingEventId);
  } catch {
    await SecureStore.deleteItemAsync(storageKey);
    return false;
  }

  await Calendar.updateEventAsync(existingEventId, buildDatePlanCalendarEvent(plan));
  return true;
}

export async function removeDatePlanFromDeviceCalendar(
  planId: string
): Promise<boolean> {
  if (Platform.OS === 'web') return false;

  const storageKey = eventStorageKey(planId);
  const existingEventId = await SecureStore.getItemAsync(storageKey);
  if (!existingEventId) return false;

  await ensureCalendarPermission();

  try {
    await Calendar.getEventAsync(existingEventId);
  } catch {
    await SecureStore.deleteItemAsync(storageKey);
    return false;
  }

  await Calendar.deleteEventAsync(existingEventId);
  await SecureStore.deleteItemAsync(storageKey);
  return true;
}
