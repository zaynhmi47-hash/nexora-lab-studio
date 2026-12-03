export class CalendarPermissionError extends Error {
  readonly code = 'CALENDAR_PERMISSION_DENIED';

  constructor(message: string) {
    super(message);
    this.name = 'CalendarPermissionError';
  }
}

export function isCalendarPermissionError(error: unknown): error is CalendarPermissionError {
  return error instanceof CalendarPermissionError
    || (typeof error === 'object' && error !== null && 'code' in error
      && (error as { code?: unknown }).code === 'CALENDAR_PERMISSION_DENIED');
}

export type DatePlanCalendarInput = {
  title: string;
  starts_at: string;
  timezone: string;
  location_name: string;
  notes?: string | null;
};

export type DatePlanCalendarEventDetails = {
  title: string;
  startDate: Date;
  endDate: Date;
  timeZone: string;
  endTimeZone: string;
  location: string;
  notes: string;
};

export function buildDatePlanCalendarEvent(
  plan: DatePlanCalendarInput
): DatePlanCalendarEventDetails {
  const startDate = new Date(plan.starts_at);
  if (!Number.isFinite(startDate.getTime())) {
    throw new Error('Waktu rencana tidak valid dan tidak dapat dimasukkan ke kalender.');
  }

  if (!plan.timezone?.trim()) {
    throw new Error('Zona waktu rencana belum tersedia.');
  }

  try {
    new Intl.DateTimeFormat('id-ID', { timeZone: plan.timezone }).format(startDate);
  } catch {
    throw new Error('Zona waktu rencana tidak valid.');
  }

  const title = plan.title.trim();
  if (!title) {
    throw new Error('Judul rencana belum tersedia.');
  }

  const location = plan.location_name.trim();
  if (!location) {
    throw new Error('Tempat pertemuan belum tersedia.');
  }

  const notes = [
    plan.notes?.trim() ? 'Catatan: ' + plan.notes.trim() : '',
    'Dibuat dari rencana Nexora Dating.',
  ].filter(Boolean).join('\n\n');

  return {
    title,
    startDate,
    endDate: new Date(startDate.getTime() + 60 * 60 * 1000),
    timeZone: plan.timezone,
    endTimeZone: plan.timezone,
    location,
    notes,
  };
}


/**
 * Persist the local event reference only after creation. If persistence fails,
 * remove the newly-created event; if cleanup also fails, expose its ID so the
 * user can find and remove the orphan rather than silently creating duplicates.
 */
export async function persistCalendarEventMapping(
  eventId: string,
  persist: () => Promise<void>,
  rollback: () => Promise<void>,
): Promise<void> {
  try {
    await persist();
  } catch (persistError) {
    try {
      await rollback();
    } catch {
      throw new Error(
        `Kalender gagal menyimpan referensi acara dan pembersihan otomatis juga gagal. Hapus acara dengan ID ${eventId} secara manual agar tidak terjadi duplikasi.`,
      );
    }
    throw persistError;
  }
}


/**
 * Resolve a stored device-event reference. Only a confirmed null result means
 * the event was deleted outside the app; provider errors propagate and retain
 * the mapping so a temporary failure cannot trigger duplicate event creation.
 */
export async function resolveCalendarEventMapping<T>(
  eventId: string,
  getEvent: (id: string) => Promise<T | null>,
  clearMapping: () => Promise<void>,
): Promise<T | null> {
  const event = await getEvent(eventId);
  if (event === null) {
    await clearMapping();
    return null;
  }
  return event;
}

let calendarCleanupQueueOperation: Promise<unknown> = Promise.resolve();

/** Serialize durable cleanup queue read/modify/write operations in this JS runtime. */
export function withCalendarCleanupQueueLock<T>(operation: () => Promise<T>): Promise<T> {
  const pending = calendarCleanupQueueOperation.then(operation, operation);
  calendarCleanupQueueOperation = pending.then(() => undefined, () => undefined);
  return pending;
}

const calendarSyncInFlight = new Map<string, Promise<unknown>>();

/**
 * Serialize calendar mutations for one plan. Different plans remain
 * independent. A failed operation does not poison the queue, and the lock is
 * released after each operation so a later retry can proceed.
 */
export function withCalendarSyncLock<T>(
  planId: string,
  operation: () => Promise<T>,
): Promise<T> {
  const previous = calendarSyncInFlight.get(planId);
  const pending = (previous ? previous.catch(() => undefined) : Promise.resolve())
    .then(operation);

  calendarSyncInFlight.set(planId, pending);
  void pending.finally(() => {
    if (calendarSyncInFlight.get(planId) === pending) {
      calendarSyncInFlight.delete(planId);
    }
  }).catch(() => {
    // The returned promise remains responsible for reporting operation errors.
  });

  return pending;
}


const inactiveDatePlanIds = new Set<string>();

/**
 * Prevent stale async callbacks from recreating an event after the plan has
 * been cancelled or completed in this app session.
 */
export function markDatePlanCalendarInactive(planId: string): void {
  inactiveDatePlanIds.add(planId);
}

export function assertDatePlanCalendarActive(planId: string): void {
  if (inactiveDatePlanIds.has(planId)) {
    throw new Error('Rencana ini sudah dibatalkan atau diselesaikan. Sinkronisasi kalender tidak dilanjutkan.');
  }
}

/** Return only server-confirmed terminal plans that require local calendar cleanup. */
export function getTerminalDatePlanIds(
  plans: ReadonlyArray<{ id: string; status: string }>,
): string[] {
  return plans
    .filter((plan) => plan.status === 'cancelled' || plan.status === 'completed')
    .map((plan) => plan.id);
}

/** Persist and clean up terminal plans independently; retain failures for an explicit retry. */
export async function reconcileTerminalDatePlanCalendars(
  plans: ReadonlyArray<{ id: string; status: string }>,
  markInactive: (planId: string) => Promise<void>,
  removeCalendarEvent: (planId: string) => Promise<unknown>,
): Promise<string[]> {
  const failedPlanIds: string[] = [];
  for (const planId of getTerminalDatePlanIds(plans)) {
    try {
      await markInactive(planId);
      await removeCalendarEvent(planId);
    } catch {
      failedPlanIds.push(planId);
    }
  }
  return failedPlanIds;
}

/** Merge terminal IDs into a durable cleanup queue without duplicating work. */
export function mergeCalendarCleanupQueue(
  pendingIds: ReadonlyArray<string>,
  terminalIds: ReadonlyArray<string>,
): string[] {
  return [...new Set([...pendingIds, ...terminalIds].filter((id) => Boolean(id)))];
}

/** Process persisted cleanup IDs; only remove an ID after cleanup and queue persistence succeed. */
export async function processCalendarCleanupQueue(
  pendingIds: ReadonlyArray<string>,
  markInactive: (planId: string) => Promise<void>,
  removeCalendarEvent: (planId: string) => Promise<unknown>,
  persistRemaining: (remainingIds: string[]) => Promise<void>,
): Promise<string[]> {
  let remaining = [...new Set(pendingIds)];
  const failed: string[] = [];
  for (const planId of [...remaining]) {
    try {
      await markInactive(planId);
      await removeCalendarEvent(planId);
      const next = remaining.filter((id) => id !== planId);
      await persistRemaining(next);
      remaining = next;
    } catch {
      failed.push(planId);
    }
  }
  return mergeCalendarCleanupQueue(remaining, failed);
}
