import test from "node:test";
import assert from "node:assert/strict";
import { createTurnExecutionGate } from "../src/turn-execution-gate.ts";

test("only one delayed action can acquire a turn gate", () => {
  const gate = createTurnExecutionGate();
  assert.equal(gate.tryAcquire(), true);
  assert.equal(gate.tryAcquire(), false);
  assert.equal(gate.isLocked(), true);
});

test("cancelling a delayed action releases the gate for foreground resume", () => {
  const gate = createTurnExecutionGate();
  assert.equal(gate.tryAcquire(), true);
  gate.release();
  assert.equal(gate.isLocked(), false);
  assert.equal(gate.tryAcquire(), true);
});

test("a completed turn stays locked until the turn owner changes", () => {
  const gate = createTurnExecutionGate();
  assert.equal(gate.tryAcquire(), true);
  // Rerenders do not release a completed action's lock.
  assert.equal(gate.tryAcquire(), false);
  gate.release();
  assert.equal(gate.tryAcquire(), true);
});

test("independent game screens have independent execution gates", () => {
  const remi = createTurnExecutionGate();
  const gaple = createTurnExecutionGate();
  assert.equal(remi.tryAcquire(), true);
  assert.equal(gaple.tryAcquire(), true);
  assert.equal(remi.tryAcquire(), false);
  assert.equal(gaple.tryAcquire(), false);
});
