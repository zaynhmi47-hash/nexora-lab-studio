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
    location: plan.location_name.trim(),
    notes,
  };
}

/**
 * Decide whether a stored calendar event can be updated or must be recreated.
 * Expo Calendar returns null when the event no longer exists.
 */
export function getCalendarEventRecoveryAction(
  existingEvent: unknown | null
): 'update' | 'recreate' {
  return existingEvent === null ? 'recreate' : 'update';
}
