import assert from 'node:assert/strict';
import test from 'node:test';
import { formatDateTimeInTimezone, parseLocalDateTime } from './date-time.ts';
import { CalendarPermissionError, isCalendarPermissionError, assertDatePlanCalendarActive, buildDatePlanCalendarEvent, getTerminalDatePlanIds, mergeCalendarCleanupQueue, processCalendarCleanupQueue, reconcileTerminalDatePlanCalendars, markDatePlanCalendarInactive, persistCalendarEventMapping, resolveCalendarEventMapping, withCalendarSyncLock, withCalendarCleanupQueueLock } from './calendar/calendar-event.ts';

test('parses a valid future-format local date and time', () => {
  const parsed = parseLocalDateTime('2026-12-25', '16:30');
  assert.ok(parsed instanceof Date);
  assert.equal(parsed.getFullYear(), 2026);
  assert.equal(parsed.getMonth(), 11);
  assert.equal(parsed.getDate(), 25);
  assert.equal(parsed.getHours(), 16);
  assert.equal(parsed.getMinutes(), 30);
});

test('accepts leap days only in leap years', () => {
  assert.ok(parseLocalDateTime('2024-02-29', '09:00'));
  assert.equal(parseLocalDateTime('2025-02-29', '09:00'), null);
});

test('rejects impossible dates and unsupported years', () => {
  assert.equal(parseLocalDateTime('2026-02-30', '10:00'), null);
  assert.equal(parseLocalDateTime('2026-13-01', '10:00'), null);
  assert.equal(parseLocalDateTime('0999-12-31', '10:00'), null);
});

test('rejects malformed date and time formats', () => {
  assert.equal(parseLocalDateTime('26-12-01', '10:00'), null);
  assert.equal(parseLocalDateTime('2026-12-01', '1:00'), null);
  assert.equal(parseLocalDateTime('2026-12-01', '10:0'), null);
});

test('rejects out-of-range clock values', () => {
  assert.equal(parseLocalDateTime('2026-12-01', '24:00'), null);
  assert.equal(parseLocalDateTime('2026-12-01', '23:60'), null);
  assert.equal(parseLocalDateTime('2026-12-01', '-1:00'), null);
});


test('builds a one-hour calendar event using the agreed timezone and location', () => {
  const event = buildDatePlanCalendarEvent({
    title: 'Ngopi santai',
    starts_at: '2026-12-25T08:30:00.000Z',
    timezone: 'Asia/Makassar',
    location_name: 'Kendari',
    notes: 'Bertemu di area publik.',
  });

  assert.equal(event.title, 'Ngopi santai');
  assert.equal(event.startDate.toISOString(), '2026-12-25T08:30:00.000Z');
  assert.equal(event.endDate.toISOString(), '2026-12-25T09:30:00.000Z');
  assert.equal(event.timeZone, 'Asia/Makassar');
  assert.equal(event.location, 'Kendari');
  assert.match(event.notes, /Bertemu di area publik/);
});

test('rejects invalid event timestamps and timezones', () => {
  assert.throws(() => buildDatePlanCalendarEvent({
    title: 'Ngopi santai',
    starts_at: 'not-a-date',
    timezone: 'Asia/Makassar',
    location_name: 'Kendari',
    notes: '',
  }), /waktu rencana tidak valid/i);

  assert.throws(() => buildDatePlanCalendarEvent({
    title: 'Ngopi santai',
    starts_at: '2026-12-25T08:30:00.000Z',
    timezone: 'Mars/Olympus',
    location_name: 'Kendari',
    notes: '',
  }), /zona waktu/i);
});


test('trims calendar event title and location and keeps optional notes safe', () => {
  const event = buildDatePlanCalendarEvent({
    title: '  First date  ',
    starts_at: '2026-12-25T08:30:00.000Z',
    timezone: 'Asia/Makassar',
    location_name: '  Kendari  ',
    notes: '   ',
  });

  assert.equal(event.title, 'First date');
  assert.equal(event.location, 'Kendari');
  assert.match(event.notes, /Dibuat dari rencana Nexora Dating/);
  assert.doesNotMatch(event.notes, /Catatan:/);
});

test('rejects a calendar event without a meaningful title', () => {
  assert.throws(() => buildDatePlanCalendarEvent({
    title: '   ',
    starts_at: '2026-12-25T08:30:00.000Z',
    timezone: 'Asia/Makassar',
    location_name: 'Kendari',
    notes: '',
  }), /judul rencana/i);
});


test('formats a saved date plan in its agreed timezone, not the device timezone', () => {
  const formatted = formatDateTimeInTimezone(
    '2026-12-25T08:30:00.000Z',
    'Asia/Makassar',
  );

  assert.match(formatted, /25 Des 2026/i);
  assert.match(formatted, /16\.30/);
});

test('falls back safely when a saved timezone is invalid', () => {
  const formatted = formatDateTimeInTimezone(
    '2026-12-25T08:30:00.000Z',
    'Mars/Olympus',
  );

  assert.match(formatted, /UTC/);
  assert.match(formatted, /2026-12-25T08:30:00\.000Z/);
});


test('rejects a calendar event without a meaningful location', () => {
  assert.throws(() => buildDatePlanCalendarEvent({
    title: 'Ngopi santai',
    starts_at: '2026-12-25T08:30:00.000Z',
    timezone: 'Asia/Makassar',
    location_name: '   ',
    notes: '',
  }), /tempat pertemuan/i);
});


test('rolls back a newly created device event when SecureStore persistence fails', async () => {
  const originalError = new Error('SecureStore unavailable');
  let deletedEventId = '';

  await assert.rejects(
    persistCalendarEventMapping(
      'device-event-123',
      async () => { throw originalError; },
      async () => { deletedEventId = 'device-event-123'; },
    ),
    (error) => error === originalError,
  );

  assert.equal(deletedEventId, 'device-event-123');
});

test('exposes the orphan event ID when calendar rollback also fails', async () => {
  await assert.rejects(
    persistCalendarEventMapping(
      'orphan-event-456',
      async () => { throw new Error('SecureStore unavailable'); },
      async () => { throw new Error('Calendar deletion denied'); },
    ),
    /orphan-event-456/,
  );
});


test('serializes overlapping calendar sync requests for the same plan', async () => {
  let operationCount = 0;
  let releaseFirst;
  const first = withCalendarSyncLock('plan-1', () => {
    operationCount += 1;
    return new Promise((resolve) => { releaseFirst = resolve; });
  });
  const second = withCalendarSyncLock('plan-1', async () => {
    operationCount += 1;
    return 'updated';
  });

  await Promise.resolve();
  assert.equal(operationCount, 1);
  releaseFirst('created');
  assert.equal(await first, 'created');
  assert.equal(await second, 'updated');
  assert.equal(operationCount, 2);

  const retry = await withCalendarSyncLock('plan-1', async () => {
    operationCount += 1;
    return 'retried';
  });
  assert.equal(retry, 'retried');
  assert.equal(operationCount, 3);
});

test('calendar sync locks are isolated between different plans', async () => {
  let releaseFirst;
  let releaseSecond;
  const first = withCalendarSyncLock('plan-a', () => new Promise((resolve) => { releaseFirst = resolve; }));
  const second = withCalendarSyncLock('plan-b', () => new Promise((resolve) => { releaseSecond = resolve; }));

  await Promise.resolve();
  assert.equal(typeof releaseFirst, 'function');
  assert.equal(typeof releaseSecond, 'function');

  releaseFirst('first');
  releaseSecond('second');
  assert.equal(await first, 'first');
  assert.equal(await second, 'second');
});


test('calendar sync lock serializes sync, update and removal operations for one plan', async () => {
  const order = [];
  let releaseSync;
  const sync = withCalendarSyncLock('plan-lifecycle', () => new Promise((resolve) => {
    order.push('sync-started');
    releaseSync = () => resolve('synced');
  }));
  const update = withCalendarSyncLock('plan-lifecycle', async () => {
    order.push('update-started');
    return 'updated';
  });
  const remove = withCalendarSyncLock('plan-lifecycle', async () => {
    order.push('remove-started');
    return 'removed';
  });

  await Promise.resolve();
  assert.deepEqual(order, ['sync-started']);
  releaseSync();
  assert.equal(await sync, 'synced');
  assert.equal(await update, 'updated');
  assert.equal(await remove, 'removed');
  assert.deepEqual(order, ['sync-started', 'update-started', 'remove-started']);
});


test('calendar sync queue continues after a failed operation', async () => {
  const failure = withCalendarSyncLock('plan-retry', async () => {
    throw new Error('temporary calendar failure');
  });
  const retry = withCalendarSyncLock('plan-retry', async () => 'recovered');

  await assert.rejects(failure, /temporary calendar failure/);
  assert.equal(await retry, 'recovered');
});


test('blocks a queued calendar sync when the plan is cancelled before it starts', async () => {
  let releaseFirst;
  const order = [];
  const first = withCalendarSyncLock('plan-cancelled', () => new Promise((resolve) => {
    order.push('first-started');
    releaseFirst = resolve;
  }));
  const staleSync = withCalendarSyncLock('plan-cancelled', async () => {
    assertDatePlanCalendarActive('plan-cancelled');
    order.push('stale-sync-started');
  });
  await Promise.resolve();

  markDatePlanCalendarInactive('plan-cancelled');
  const removal = withCalendarSyncLock('plan-cancelled', async () => {
    order.push('removal-started');
    return 'removed';
  });

  releaseFirst('done');
  await first;
  await assert.rejects(staleSync, /dibatalkan atau diselesaikan/i);
  assert.equal(await removal, 'removed');
  assert.deepEqual(order, ['first-started', 'removal-started']);
});

test('keeps other plans eligible when one plan becomes inactive', () => {
  assertDatePlanCalendarActive('unrelated-active-plan');
  markDatePlanCalendarInactive('inactive-plan');
  assert.throws(() => assertDatePlanCalendarActive('inactive-plan'), /dibatalkan atau diselesaikan/i);
  assert.doesNotThrow(() => assertDatePlanCalendarActive('unrelated-active-plan'));
});


test('classifies calendar permission failures separately from storage and provider errors', () => {
  const permissionError = new CalendarPermissionError('Calendar access denied');
  assert.equal(permissionError.code, 'CALENDAR_PERMISSION_DENIED');
  assert.equal(isCalendarPermissionError(permissionError), true);
  assert.equal(isCalendarPermissionError(new Error('SecureStore unavailable')), false);
  assert.equal(isCalendarPermissionError({ code: 'CALENDAR_PERMISSION_DENIED' }), true);
});


test('clears a calendar event mapping only after the provider confirms the event is missing', async () => {
  let cleared = 0;
  const found = await resolveCalendarEventMapping(
    'event-existing',
    async () => ({ id: 'event-existing' }),
    async () => { cleared += 1; },
  );
  assert.deepEqual(found, { id: 'event-existing' });
  assert.equal(cleared, 0);

  const missing = await resolveCalendarEventMapping(
    'event-deleted-externally',
    async () => null,
    async () => { cleared += 1; },
  );
  assert.equal(missing, null);
  assert.equal(cleared, 1);
});

test('does not continue calendar recovery when clearing a confirmed stale mapping fails', async () => {
  const storageError = new Error('SecureStore delete failed');
  let clearAttempts = 0;

  await assert.rejects(
    resolveCalendarEventMapping(
      'event-stale-storage-failure',
      async () => null,
      async () => {
        clearAttempts += 1;
        throw storageError;
      },
    ),
    (error) => error === storageError,
  );

  assert.equal(clearAttempts, 1);
});

test('recognizes only explicit calendar permission denial as a settings-recovery error', () => {
  assert.equal(isCalendarPermissionError(new CalendarPermissionError('permission denied')), true);
  assert.equal(isCalendarPermissionError({ code: 'CALENDAR_PERMISSION_DENIED' }), true);
  assert.equal(isCalendarPermissionError(new Error('SecureStore unavailable')), false);
  assert.equal(isCalendarPermissionError({ code: 'E_CALENDAR_PROVIDER' }), false);
});

test('retains the calendar mapping when provider lookup fails transiently', async () => {
  let cleared = false;
  const providerError = new Error('Calendar provider temporarily unavailable');

  await assert.rejects(
    resolveCalendarEventMapping(
      'event-provider-error',
      async () => { throw providerError; },
      async () => { cleared = true; },
    ),
    (error) => error === providerError,
  );
  assert.equal(cleared, false);
});


test('reconciles only server-confirmed cancelled and completed plans for calendar cleanup', () => {
  const ids = getTerminalDatePlanIds([
    { id: 'plan-proposed', status: 'proposed' },
    { id: 'plan-accepted', status: 'accepted' },
    { id: 'plan-declined', status: 'declined' },
    { id: 'plan-cancelled', status: 'cancelled' },
    { id: 'plan-completed', status: 'completed' },
  ]);

  assert.deepEqual(ids, ['plan-cancelled', 'plan-completed']);
});


test('calendar cleanup reconciliation retries only server-confirmed terminal plans', async () => {
  const marked = [];
  const removed = [];
  const failures = await reconcileTerminalDatePlanCalendars(
    [
      { id: 'plan-accepted', status: 'accepted' },
      { id: 'plan-cancelled', status: 'cancelled' },
      { id: 'plan-completed', status: 'completed' },
      { id: 'plan-proposed', status: 'proposed' },
    ],
    async (id) => { marked.push(id); },
    async (id) => { removed.push(id); },
  );

  assert.deepEqual(marked, ['plan-cancelled', 'plan-completed']);
  assert.deepEqual(removed, ['plan-cancelled', 'plan-completed']);
  assert.deepEqual(failures, []);
});

test('retains failed permission cleanup for a later retry and does not create events', async () => {
  let attempts = 0;
  let creations = 0;
  const plans = [{ id: 'plan-permission-revoked', status: 'cancelled' }];
  const markInactive = async () => {};
  const remove = async () => {
    attempts += 1;
    if (attempts === 1) throw new CalendarPermissionError('Calendar access revoked');
  };

  const firstFailures = await reconcileTerminalDatePlanCalendars(plans, markInactive, remove);
  assert.deepEqual(firstFailures, ['plan-permission-revoked']);
  assert.equal(creations, 0);

  const retryFailures = await reconcileTerminalDatePlanCalendars(plans, markInactive, remove);
  assert.deepEqual(retryFailures, []);
  assert.equal(attempts, 2);
  assert.equal(creations, 0);
});

test('does not attempt calendar removal if terminal marker persistence fails', async () => {
  let removeAttempts = 0;
  const failures = await reconcileTerminalDatePlanCalendars(
    [{ id: 'plan-marker-failure', status: 'completed' }],
    async () => { throw new Error('SecureStore unavailable'); },
    async () => { removeAttempts += 1; },
  );

  assert.deepEqual(failures, ['plan-marker-failure']);
  assert.equal(removeAttempts, 0);
});


test('continues terminal cleanup for other plans when one plan fails', async () => {
  const removed = [];
  const failures = await reconcileTerminalDatePlanCalendars(
    [
      { id: 'plan-fails', status: 'cancelled' },
      { id: 'plan-succeeds', status: 'completed' },
    ],
    async () => {},
    async (id) => {
      if (id === 'plan-fails') throw new CalendarPermissionError('Calendar permission revoked');
      removed.push(id);
    },
  );

  assert.deepEqual(failures, ['plan-fails']);
  assert.deepEqual(removed, ['plan-succeeds']);
});


test('merges persisted cleanup IDs with new terminal plans without duplicates', () => {
  assert.deepEqual(
    mergeCalendarCleanupQueue(['plan-old', 'plan-repeat'], ['plan-repeat', 'plan-new', '']),
    ['plan-old', 'plan-repeat', 'plan-new'],
  );
});

test('drains a durable cleanup queue only after event removal and queue persistence', async () => {
  const removed = [];
  const persisted = [];
  const failures = await processCalendarCleanupQueue(
    ['plan-a', 'plan-b'],
    async () => {},
    async (id) => { removed.push(id); },
    async (remaining) => { persisted.push([...remaining]); },
  );

  assert.deepEqual(removed, ['plan-a', 'plan-b']);
  assert.deepEqual(persisted, [['plan-b'], []]);
  assert.deepEqual(failures, []);
});

test('retains cleanup IDs when permission or SecureStore queue persistence fails', async () => {
  const removed = [];
  const persistAttempts = [];
  const failures = await processCalendarCleanupQueue(
    ['plan-permission', 'plan-storage'],
    async () => {},
    async (id) => {
      if (id === 'plan-permission') throw new CalendarPermissionError('Calendar permission revoked');
      removed.push(id);
    },
    async (remaining) => {
      persistAttempts.push([...remaining]);
      if (remaining.includes('plan-permission')) throw new Error('SecureStore write failed');
    },
  );

  assert.deepEqual(removed, ['plan-storage']);
  assert.deepEqual(persistAttempts, [['plan-permission']]);
  assert.deepEqual(failures, ['plan-permission', 'plan-storage']);
});


test('recovers when event deletion succeeds but persisting the queue removal fails', async () => {
  let eventExists = true;
  let removalAttempts = 0;
  let persistAttempts = 0;

  const firstAttempt = await processCalendarCleanupQueue(
    ['plan-crash-window'],
    async () => {},
    async () => {
      removalAttempts += 1;
      // Calendar deletion is idempotent: a retry sees an already missing event.
      eventExists = false;
    },
    async () => {
      persistAttempts += 1;
      throw new Error('SecureStore write failed after event deletion');
    },
  );

  assert.deepEqual(firstAttempt, ['plan-crash-window']);
  assert.equal(eventExists, false);
  assert.equal(removalAttempts, 1);

  const retry = await processCalendarCleanupQueue(
    firstAttempt,
    async () => {},
    async () => {
      removalAttempts += 1;
      eventExists = false;
    },
    async (remaining) => {
      persistAttempts += 1;
      assert.deepEqual(remaining, []);
    },
  );

  assert.deepEqual(retry, []);
  assert.equal(eventExists, false);
  assert.equal(removalAttempts, 2);
  assert.equal(persistAttempts, 2);
});

test('serializes cleanup queue read-modify-write operations and continues after failure', async () => {
  const order = [];
  let releaseFirst;
  const first = withCalendarCleanupQueueLock(async () => {
    order.push('first-start');
    await new Promise((resolve) => { releaseFirst = resolve; });
    order.push('first-end');
    return 'first';
  });
  const second = withCalendarCleanupQueueLock(async () => {
    order.push('second-start');
    return 'second';
  });

  await Promise.resolve();
  assert.deepEqual(order, ['first-start']);
  releaseFirst();
  assert.equal(await first, 'first');
  assert.equal(await second, 'second');
  assert.deepEqual(order, ['first-start', 'first-end', 'second-start']);

  await assert.rejects(
    withCalendarCleanupQueueLock(async () => {
      order.push('failed-operation');
      throw new Error('storage unavailable');
    }),
    /storage unavailable/,
  );
  assert.equal(
    await withCalendarCleanupQueueLock(async () => {
      order.push('recovered-operation');
      return 'recovered';
    }),
    'recovered',
  );
  assert.deepEqual(order.slice(-2), ['failed-operation', 'recovered-operation']);
});
