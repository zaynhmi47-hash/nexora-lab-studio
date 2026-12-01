import assert from 'node:assert/strict';
import test from 'node:test';
import { parseLocalDateTime } from './date-time.ts';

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
