import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';
import { healthApi, type Medication } from '@/lib/health-api';

const ENABLED_KEY = '@nexora/health/medication-reminders-enabled';
const REMINDER_KIND = 'health-medication-reminder';
const LOOKAHEAD_DAYS = 14;
const MAX_PENDING_REMINDERS = 60;

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: false,
    shouldSetBadge: false,
  }),
});

export type MedicationReminderSyncResult = {
  enabled: boolean;
  scheduled: number;
  skipped: number;
  truncated: boolean;
};

export async function areMedicationRemindersEnabled(): Promise<boolean> {
  return (await AsyncStorage.getItem(ENABLED_KEY)) === 'true';
}

function localDateKey(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

async function getExistingMedicationReminders(profileId?: string) {
  const scheduled = await Notifications.getAllScheduledNotificationsAsync();
  return scheduled.filter(item =>
    item.content.data?.kind === REMINDER_KIND &&
    (!profileId || item.content.data?.profileId === profileId),
  );
}

async function cancelMedicationReminders(items: Notifications.NotificationRequest[]) {
  await Promise.all(items.map(item => Notifications.cancelScheduledNotificationAsync(item.identifier)));
}

function buildReminderCandidates(
  medications: Medication[],
  now: Date,
): { medication: Medication; triggerDate: Date }[] {
  const candidates: { medication: Medication; triggerDate: Date }[] = [];
  const today = localDateKey(now);

  for (const medication of medications) {
    if (
      medication.status !== 'active' ||
      !['daily', 'twice_daily', 'three_times_daily', 'weekly', 'custom'].includes(medication.frequency)
    ) continue;

    const times = [...new Set(medication.scheduleTimes)].filter(value =>
      /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value),
    );
    if (
      times.length === 0 ||
      (medication.endDate && medication.endDate < today) ||
      (medication.frequency === 'weekly' &&
        (!medication.daysOfWeek?.length ||
          medication.daysOfWeek.some(day => !Number.isInteger(day) || day < 1 || day > 7)))
    ) continue;

    for (let offset = 0; offset < LOOKAHEAD_DAYS; offset += 1) {
      const day = new Date(now.getFullYear(), now.getMonth(), now.getDate() + offset);
      const dayKey = localDateKey(day);
      const isoWeekday = day.getDay() === 0 ? 7 : day.getDay();
      if (dayKey < medication.startDate || (medication.endDate && dayKey > medication.endDate)) continue;
      if (medication.frequency === 'weekly' && !medication.daysOfWeek.includes(isoWeekday)) continue;

      for (const time of times) {
        const [hour, minute] = time.split(':').map(Number);
        const triggerDate = new Date(day.getFullYear(), day.getMonth(), day.getDate(), hour, minute, 0, 0);
        // During a spring-forward DST gap, do not silently move a dose to another wall-clock time.
        if (triggerDate.getHours() !== hour || triggerDate.getMinutes() !== minute) continue;
        if (triggerDate <= now) continue;
        candidates.push({ medication, triggerDate });
      }
    }
  }
  return candidates.slice(0, MAX_PENDING_REMINDERS);
}


export async function disableMedicationReminders(): Promise<void> {
  await AsyncStorage.setItem(ENABLED_KEY, 'false');
  await cancelMedicationReminders(await getExistingMedicationReminders());
}

export async function enableMedicationReminders(
  medications: Medication[],
  profileId?: string,
): Promise<MedicationReminderSyncResult> {
  if (Platform.OS === 'android') {
    await Notifications.setNotificationChannelAsync('health-medication-reminders', {
      name: 'Pengingat obat',
      description: 'Pengingat jadwal obat yang diatur pada Nexora Health',
      importance: Notifications.AndroidImportance.DEFAULT,
      vibrationPattern: [0, 180],
      sound: null,
    });
  }

  let permission = await Notifications.getPermissionsAsync();
  if (!permission.granted) permission = await Notifications.requestPermissionsAsync();
  if (!permission.granted) {
    return { enabled: false, scheduled: 0, skipped: medications.length, truncated: false };
  }

  await AsyncStorage.setItem(ENABLED_KEY, 'true');
  return syncMedicationReminders(medications, profileId);
}

export async function syncMedicationReminders(
  medications: Medication[],
  profileId?: string,
): Promise<MedicationReminderSyncResult> {
  if (!(await areMedicationRemindersEnabled())) {
    return { enabled: false, scheduled: 0, skipped: medications.length, truncated: false };
  }

  const permission = await Notifications.getPermissionsAsync();
  if (!permission.granted) {
    await cancelMedicationReminders(await getExistingMedicationReminders(profileId));
    return { enabled: false, scheduled: 0, skipped: medications.length, truncated: false };
  }

  const candidates = buildReminderCandidates(medications, new Date());
  const existing = await getExistingMedicationReminders(profileId);
  const createdIdentifiers: string[] = [];
  try {
    // Schedule replacements first. If the OS rejects a request, retain the old schedule.
    for (const candidate of candidates) {
      const request = await Notifications.scheduleNotificationAsync({
        content: {
          title: 'Pengingat obat',
          body: 'Jadwal obat Anda telah tiba. Buka Nexora Health untuk melihat detail.',
          sound: false,
          data: {
            kind: REMINDER_KIND,
            profileId: candidate.medication.profileId,
            medicationId: candidate.medication.id,
          },
        },
        trigger: {
          type: Notifications.SchedulableTriggerInputTypes.DATE,
          date: candidate.triggerDate,
          ...(Platform.OS === 'android' ? { channelId: 'health-medication-reminders' } : {}),
        },
      });
      createdIdentifiers.push(request);
    }
  } catch (error) {
    await Promise.all(createdIdentifiers.map(identifier =>
      Notifications.cancelScheduledNotificationAsync(identifier),
    ));
    throw error;
  }

  const retained = new Set(createdIdentifiers);
  await Promise.all(existing
    .filter(item => !retained.has(item.identifier))
    .map(item => Notifications.cancelScheduledNotificationAsync(item.identifier)));

  const skipped = Math.max(0, medications.length - new Set(candidates.map(item => item.medication.id)).size);
  return {
    enabled: true,
    scheduled: candidates.length,
    skipped,
    truncated: candidates.length >= MAX_PENDING_REMINDERS,
  };
}


/** Rebuild local alarms from server schedules when the app process starts. */
export async function restoreMedicationReminders(): Promise<void> {
  if (!(await areMedicationRemindersEnabled())) return;
  const permission = await Notifications.getPermissionsAsync();
  if (!permission.granted) {
    await cancelMedicationReminders(await getExistingMedicationReminders());
    return;
  }
  const profiles = await healthApi.listProfiles();
  const groups = await Promise.all(
    profiles.filter(profile => profile.status === 'active').map(profile => healthApi.listMedications(profile.id)),
  );
  await syncMedicationReminders(groups.flat());
}
