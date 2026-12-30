# CPNS Battle 3D Rendering Architecture

## Stack

- Expo SDK 58 / React Native 0.88
- Three.js 0.187.x
- React Three Fiber 9.x using the `@react-three/fiber/native` entry point
- Expo GL 58.x for the native WebGL surface
- Expo Asset for future GLTF/texture loading
- React Native remains responsible for navigation, accessible controls, HUD, menus, and platform UI.

## Current vertical slice

`src/components/three-d/game-table-scene.tsx` provides a reusable native 3D table scene with two modes:
- `cards`: low-poly card stack and table.
- `domino`: domino tiles and table.

The Remi and Gaple screens embed this scene. React Native controls own the game state, while `@nexora/game-core` owns deterministic card/domino validation and bot move selection. 3D mesh taps feed selection state; they do not decide game legality. Remi now supports SET/RUN validation, meld planning, player meld laydown, meld display in the 3D table, deadwood calculation, score comparison, taking the visible discard when it improves the bot hand, and a bot discard choice based on meld coverage/deadwood/potential. The Remi screen now presents a round result with each side's deadwood and points, accumulates match score across rounds, supports starting the next round without losing match score, and provides a full match reset. The bot uses the shared draw/discard strategy helpers during its turn. Gaple now selects the opening tile from the dealt hands (highest double, otherwise highest pip tile) and assigns the opening turn to its owner. Players and bot draw repeatedly until a legal placement is found or the stock is exhausted. Passing is rejected while a legal move exists or stock remains. The bot prioritizes doubles, high pip value, and endpoint control. Empty-hand wins and blocked rounds return a structured score result; blocked games compare remaining pip totals and award the point difference. Each stable-ID piece now animates independently, with action context supplied by the local screen (`deal`, `draw`, `player-play`, `opponent-play`, or `discard`): new hand pieces enter from above/front, while newly placed dominoes and newly discarded cards travel from the player-side area toward the table center. Position changes use a short cubic-eased interpolation with a small arc; selection lift is local to the selected piece. Animation is presentation-only and cannot mutate game state.

Remi and Gaple now persist complete local match snapshots through `src/lib/game-session-storage.ts`, backed by AsyncStorage. The adapter stores a versioned envelope (schema version, game ID, update timestamp, state), serializes writes per game to prevent stale asynchronous writes from overtaking newer snapshots, and treats malformed or incompatible saves as unavailable rather than blocking gameplay. Each screen hydrates before enabling player actions or starting a bot turn, then saves after state changes and again when the app becomes inactive/backgrounded. Before restoring, each game validates the full card/tile inventory, unique stable IDs, meld structure, selected-piece references, score/result fields, and status consistency. Invalid or incompatible snapshots are rejected and the game falls back to a fresh deal with a visible recovery notice; storage read failures are distinguished from absent saves. A save failure is surfaced in the game HUD rather than silently presented as persisted. Bot timers are suspended while the app is backgrounded and resume from the persisted bot-turn state when the app becomes active, preventing an overlapping foreground/background bot action. A valid previous session is restored automatically; the existing reset/new-game control starts a fresh deal and replaces that game's saved session. Saves remain on the device and are not synchronized to Firebase. The storage adapter is isolated so a future account-aware cloud repository can be added without coupling game rules to Firebase.

Both Remi and Gaple now apply a short 220 ms action guard to player-triggered state transitions to reduce accidental duplicate taps. Selection and successful game actions provide lightweight Expo Haptics feedback; failures remain communicated through the existing text status. Interactive cards, dominoes, and primary controls expose accessibility roles, labels, and selected/disabled state to assistive technologies. Haptics calls are non-blocking and safely ignore platform-level failures; game rules and state remain independent of vibration support.

Gaple's opponent hand remains concealed in the interface: only the number of tiles is shown, not the hidden pip total. Player-only actions (tile selection, placement, draw, and pass) are disabled outside the player's active turn or after the round ends; draw/pass controls also reflect legal-move and stock availability. These are interface safeguards in addition to the authoritative turn and rules checks in the screen handlers.

## Performance budget

The first target is mid-range and entry-level Android devices:
- fixed device pixel ratio of 1
- antialiasing disabled
- no real-time shadows or post-processing
- simple box and sphere geometry
- limited light count
- no large GLTF assets until profiling confirms the budget
- keep menus, score, accessibility labels, and controls in React Native

The scene maps each player's hand (up to 12 visible pieces), the opponent's concealed hand (up to 10 visual backs), and live table state to stable game IDs. Opponent faces and values are never passed into the renderer; only the hand count is exposed. Two seat rings indicate whose local turn is active, reinforced by a compact React Native turn label over the scene (`GILIRAN ANDA` / `GILIRAN BOT`) so the state remains readable on small screens. Selected cards and dominoes receive a cyan base outline, brighter face material, and a raised position; this feedback is tied to the selected stable ID. The table-piece animation sequence now reacts to the screen's `animationKey`, so draw/play/discard events retrigger the lightweight motion instead of leaving existing pieces static. This is presentation-only: local React Native state remains authoritative, and no multiplayer transport is implemented yet. Gaple tiles carry pip values into 3D dot geometry; up to nine chain tiles render across the center table. Remi cards carry suit color accents; the three newest discards render as a compact stack. Player pieces sit in the foreground and table pieces in the center, while accessible React Native controls remain synchronized with the same game state. Taps return the original game ID, so selection does not depend on array position. The scene avoids whole-table movement; motion is attached to individual keyed pieces so unrelated cards and dominoes remain still. Profile frame time, memory, and thermal behavior on physical Android hardware before increasing geometry or effects.

## Remi rules and scoring conventions

The current local Remi practice mode uses a seven-card, Gin-style scoring convention rather than claiming compatibility with every regional Remi variant. Aces are low and worth 1 deadwood point; number cards use pip value; J/Q/K are worth 10. A SET is three or four cards of the same rank with distinct suits. A RUN is three or more consecutive ranks in the same suit; Ace is low only (A-2-3 is valid, Q-K-A is not). The bot selects non-overlapping melds to prioritize card coverage, then chooses a discard that improves remaining hand potential. It takes the top discard only when adding it improves that potential. Round scoring compares remaining deadwood; lower deadwood wins by the point difference, with a 25-point bonus for a zero-deadwood hand. This is an explicitly documented practice-mode scoring profile and should be versioned before online matchmaking.

## Gaple rules and scoring conventions

The local Gaple mode uses a double-six set (28 unique tiles), seven tiles dealt to each seat, and the remaining 14 tiles as stock. The opening tile is selected from the dealt hands: highest double takes precedence; if neither hand has a double, the tile with the highest pip total opens. The owner of that tile takes the first turn, and the opening tile is removed from that hand and placed on the chain.

A player who has no legal placement must draw repeatedly until a legal tile is found or the stock is empty. Passing is legal only when no legal move exists and the stock is empty. The bot uses the same draw-until-playable rule and selects moves using a lightweight heuristic that values doubles, pip total, and endpoint control. A player who empties their hand wins and receives the opponent's remaining pip total. If both players are unable to move after the stock is exhausted, the round is blocked: the lower remaining pip total wins, and the awarded points equal the difference. Equal totals produce a draw. These are the current local practice rules; regional house-rule variants should be explicit configuration before online matchmaking.

## Local rules test suite

The game-core package includes a Node built-in test suite covering Remi deck uniqueness, SET/RUN validation, Ace-low behavior, meld overlap, deadwood values, Gin-style scoring, and bot draw/discard decisions. A deterministic Remi simulation runs 12 seeded rounds through alternating player/bot turns, validates every persisted snapshot, checks the complete 52-card inventory after each transition, verifies round termination and score consistency, then validates next-round and reset snapshots. Stock exhaustion ends the round consistently for both seats; the remaining discard pile is no longer offered as an alternate draw source after the stock is empty. Gaple tests cover the 28-tile set, opening ownership and fallback selection, left/right orientation, illegal placements, draw-until-playable, pass eligibility, bot move legality, blocked-round ties, and empty-hand scoring. A deterministic simulation runs 25 seeded full Gaple rounds and checks after every turn that all 28 tile IDs remain unique across both hands, stock, and the table chain.

Run the suite from the Nexora Games workspace root with Node 24 or later:

```bash
pnpm test
```

Or run only the game-core suite:

```bash
pnpm --filter @nexora/game-core test
```

## Next implementation stages

1. Run the automated game-core suite and app typecheck/lint commands in Codespaces; resolve any failures in the new persistence and recovery paths.
2. Test process termination, background/foreground transitions, corrupt JSON, wrong schema version, duplicated/missing card or tile IDs, and a save-device failure on Android and web.
3. Verify that a restored bot turn executes exactly once and that reset creates a clean session.
4. Profile the 3D scene and persistence on entry-level Android hardware. Consider optional Firebase backup only after local recovery is reliable.

## Dependency installation

After changing package manifests, regenerate the workspace lockfile from the repository root:

```bash
cd /workspaces/nexora-lab-studio/nexora-games
pnpm install
pnpm --filter cpns-battle typecheck
pnpm --filter cpns-battle lint
```

For native device testing, create/rebuild the Expo development client after adding `expo-gl`; a previously installed client may not contain the native GL module.

## Game QA and low-end Android performance gate

The repository now has a GitHub Actions quality gate at `.github/workflows/nexora-games-quality.yml`. It runs on changes under `nexora-games/`, pull requests that touch the workspace, and manual dispatch. It installs the pinned pnpm workspace with a frozen lockfile, runs the deterministic rules/simulation suite, typechecks game-core and CPNS Battle, and runs the app lint task. A green workflow is required before treating source-level QA as passed; it does not replace physical-device testing.

### Required complete-cycle scenarios

- Remi: fresh deal → player draw → legal and illegal meld attempts → lay down meld → discard → bot draw/meld/discard → round completion → next round → full match reset.
- Gaple: opening ownership for both seats → legal placement on both ends → draw-until-playable → forced pass after stock exhaustion → blocked scoring and tie → empty-hand win → reset.
- Recovery: save during player turn and bot turn → force-close/relaunch → verify exact hand/stock/chain/score restoration → background/foreground while bot is pending → verify one bot action only → reset and relaunch.
- Fault injection: missing key, malformed JSON, unknown schema version, duplicate/missing inventory IDs, stale selected ID, and AsyncStorage read/write rejection. Invalid state must never be restored as a playable match.

### Entry-level Android acceptance targets

Use a physical Android device representative of the minimum supported class, in a release-like build, with the same test route repeated at least three times after a cold launch.

| Metric | Acceptance target |
| --- | --- |
| 3D frame pacing | Sustained 30 FPS target; 95th-percentile frame time at or below 33.3 ms during idle table and normal play |
| Interaction response | Selection and play feedback visible within 100 ms under normal thermal conditions |
| Scene stability | No crash, GL context loss loop, or steadily increasing memory across 10 consecutive rounds |
| Memory | Record baseline, peak, and post-match memory; investigate growth that does not settle after leaving the game screen |
| Thermal behavior | No persistent severe throttling during a 15-minute session |
| Session recovery | Exact state restored after force-stop; no duplicate bot move after resume |
| Storage failure | Gameplay remains available and the HUD reports that the latest save failed |

Record device model, Android version, build type, test duration, FPS/frame-time sample, memory baseline/peak/final, and observed failures. Do not infer device performance from emulator results alone. If the 3D target is missed, reduce visible opponent backs/table pieces and geometry before adding effects or assets. Keep shadows, post-processing, and high-DPR rendering disabled for the low-end profile.

### Release gate

Do not enable Firebase multiplayer or cloud session synchronization until:
1. the GitHub Actions quality workflow is green;
2. all required complete-cycle and recovery scenarios pass on a physical Android device;
3. memory and frame-pacing measurements meet the acceptance targets or have an explicitly approved device-tier fallback; and
4. any discovered defects are fixed and retested.

### In-app 3D diagnostics

In development builds, the table scene displays a compact FPS estimate and rolling 95th-percentile frame time. Frame samples are bounded to the most recent 120 frames; React state is updated once per second rather than on every render frame. The Canvas render loop is paused while the app is inactive/backgrounded and resumes when active. These diagnostics are development-only and are not a substitute for Android system profiling. React Native does not expose reliable process memory and thermal metrics through this scene; collect those separately with Android Studio Profiler or Android platform tools on a physical device. Do not add per-frame logging or production telemetry to the render loop.


## Extracted session-integrity validators

Remi and Gaple persisted-state validation now lives in the pure `@nexora/game-core` module `src/game-session-validation.ts`, rather than inside React Native screens. The screens pass the exported validators directly to the local session loader. This keeps recovery rules independently testable in Node without importing React Native or AsyncStorage.

The Remi validator checks canonical rank/suit/color/ID combinations, a complete 52-card inventory with no duplicates, valid semantic SET/RUN melds, meld identity, selected-card references, nonnegative match scores and result values, and phase/status/result consistency. The Gaple validator checks all 28 canonical double-six tiles, unique inventory, a connected oriented chain, selected-tile references, nonnegative and hand-consistent round pip totals, winner/status agreement, and score-difference consistency.

A separate Node test file, `tests/game-session-validation.test.mjs`, covers valid snapshots and representative corruption cases for both games, including a valid Remi table meld. It is included by the existing `tests/*.test.mjs` test command. These tests have been authored but have not yet been executed in Codespaces or CI; a passing workflow is still required before marking automated QA complete.


## Persistence adapter testability

The versioned session envelope and persistence orchestration now live in the pure `@nexora/game-core` module `src/session-persistence.ts`. The application adapter in `apps/cpns-battle/src/lib/game-session-storage.ts` supplies AsyncStorage as a driver and retains the existing game-specific key prefix and schema version.

`createGameSessionStore` accepts a minimal asynchronous driver (`getItem`, `setItem`, `removeItem`) plus optional schema version, key prefix, and clock. This makes persistence behavior testable without a React Native runtime. Reads distinguish missing, malformed/invalid, and unavailable storage. Writes are serialized per game; failed writes do not poison later writes. Clears are queued through the same per-game sequence so a concurrent save cannot silently race a clear. Validator exceptions are treated as invalid persisted data.

The Node test suite adds nine persistence tests covering round-trip, missing/unavailable distinction, corrupt JSON and envelopes, throwing validators, ordered writes, recovery after write failure, clear ordering/removal errors, and envelope validation. The tests are committed but have not been run in this environment. CI and device verification remain outstanding.


## Recovery fault-injection hardening

The Remi and Gaple bot-turn effects now use a component-lifetime execution lock. The lock is acquired before scheduling the delayed bot action, preventing a rerender caused by intermediate state updates from scheduling a second bot action for the same active turn. If the app backgrounds before the timer fires, cleanup releases the lock so the action can be rescheduled on foreground. Once execution begins, the lock remains held until the turn changes or the round ends. A cold process restart creates a fresh lock and resumes from the last committed snapshot; the bot action is therefore replayed only when the persisted state still says it is the bot's turn.

The persistence test driver now exercises fault scenarios across process boundaries: a rejected write preserves the prior committed snapshot, repeated cold restarts restore the exact same committed state, and a deliberately delayed earlier write cannot overtake a later write. These are deterministic adapter-level tests; Android force-stop, OS process death during native AsyncStorage writes, and physical-device bot timing still require runtime verification.


## Deterministic bot-turn execution gate

The single-flight bot guard is extracted into the pure game-core utility `createTurnExecutionGate`. Remi and Gaple each hold an independent gate for the mounted screen. A bot effect must acquire the gate before scheduling its delayed action; duplicate effect invocations cannot acquire it. Effect cleanup releases the gate only when the delayed callback did not begin (for example, backgrounding before the delay expires). Once execution begins, the gate remains locked through intermediate state updates and is released when the turn changes or the round ends.

Four focused Node tests cover duplicate acquisition, cancellation/resume, completed-turn locking across rerenders, and independent Remi/Gaple gates. This verifies the synchronous guard contract separately from React Native scheduling. It does not establish exactly-once behavior across a device crash during an already executing state transition; the durable snapshot remains the recovery boundary.


## Lifecycle recovery hardening

The Remi and Gaple hydration paths now handle unexpected promise rejection as a storage-unavailable result and always leave the loading state in a settled state while the screen remains mounted. This prevents a rejected loader from leaving player controls permanently disabled. Background/inactive saves now update the same visible save-failure state as ordinary state-change saves; a later successful save clears that warning. The lifecycle listener guards pending save callbacks after unmount so they cannot update a disposed screen. The save warning takes precedence over the initial restore notice, ensuring a failed background checkpoint is not hidden by an earlier successful restore message.

These changes harden the React Native screen integration but do not replace force-stop testing. Verify on device that background saves complete before OS suspension where possible, that rejected storage operations remain visible, and that a subsequent successful write clears the warning. Automated tests, app typecheck/lint, and physical-device verification remain outstanding until the workspace workflow is run.


## Session lifecycle test harness

The shared `@nexora/game-core` module `src/session-lifecycle.ts` now coordinates screen-level hydration and persistence for Remi and Gaple. It gates writes until hydration settles, converts unexpected read rejection into an unavailable result, and exposes separate normal, background, and replacement checkpoint entry points. Save operations return an explicit success boolean, allowing the screens to keep the storage warning synchronized with both foreground state changes and background checkpoints. Both game screens now use this coordinator rather than duplicating load/save orchestration.

`tests/session-lifecycle.test.mjs` adds deterministic lifecycle scenarios using a fake store: no writes before hydration, restored-state application before persistence, rejected-load recovery, latest-snapshot background checkpoint, write failure followed by successful retry, reset/replacement snapshot, and isolation between Remi and Gaple keys. The existing `tests/*.test.mjs` command automatically includes this file. These tests are authored but still require execution in Codespaces or CI; they do not replace native AppState and force-stop verification.


## Atomic Remi meld placement and match scoring

Remi meld placement now runs through the pure game-core helper `placeRemiMeld`. It validates the selected IDs as a unique selection, confirms every selected card exists in the player's hand, rejects duplicate identities in the hand or existing table melds, validates the SET/RUN, and returns the new meld together with the remaining hand as one immutable result. The screen applies that result rather than independently rebuilding the meld and filtering cards. This keeps the UI transition aligned with the persisted 52-card inventory validator.

Cumulative match scoring now uses `addRemiRoundScore`, a pure immutable transition shared by the screen and tests. The new regression cases cover valid meld placement followed by a full 52-card snapshot validation, duplicate/missing/invalid selections, overlap with an existing table meld, and cumulative score retention across consecutive rounds. The tests are authored; execution in Node/CI and app typecheck remain required before marking the change verified.

## Atomic Remi bot-turn commit and restart replay

The local Remi bot now resolves a complete turn through the pure game-core function `resolveRemiBotTurn`. The function accepts one validated session snapshot and returns one immutable next snapshot containing the bot hand, stock, discard pile, turn/phase, result, cumulative score, animation key, and status. It does not issue partial React state updates. A second call with the committed snapshot is a no-op because the turn is no longer an active bot turn; this prevents replay from applying the same card movement or score twice.

The screen writes this complete next snapshot through the serialized session lifecycle before publishing its fields to React state. While the write is pending, a pending-commit reference remains authoritative for background checkpoints so a rerender cannot replace it with an older render snapshot. On restart, recovery therefore sees the prior bot-turn snapshot if the write did not commit, or the complete next-turn snapshot if it did. Replaying from the prior snapshot is deterministic because the bot decision uses the saved card state and does not reshuffle or generate random values.

This is a local write-before-publish recovery boundary, not a database transaction across the operating system's native storage layer. If AsyncStorage reports a failed write, the screen still advances for playability and displays the save warning; a force-stop at that exact point can restore the previous bot turn and replay the deterministic action. Physical Android force-stop/background testing and CI execution remain required. The new `tests/remi-turn.test.mjs` covers complete snapshot validity, replay idempotence, stock-exhaustion scoring exactly once, and no-op behavior outside an active bot turn.

## Atomic Gaple bot-turn commit and restart replay

Gaple bot execution now uses the pure game-core transition `resolveGapleBotTurn`. The helper resolves immediate placement, draw-until-playable, pass, blocked scoring, and empty-hand wins into one immutable `GapleSessionSnapshot`. Tile movement, stock consumption, chain orientation, turn ownership, result status, and animation metadata are returned together. A second call with a committed snapshot is a no-op because the turn has moved to the player or the round has ended.

The screen persists the complete result before publishing its fields to React state. A pending-commit reference remains authoritative for background checkpoints while the write is in flight. If the process restarts before a commit is durable, the saved bot-turn snapshot can be replayed deterministically; if the next snapshot was committed, the bot turn is not applied again. The resolver does not randomize or reshuffle tiles, so replaying the same prior snapshot yields the same decision.

The new `tests/gaple-turn.test.mjs` covers a normal bot placement, draw-until-playable, blocked-round scoring, empty-hand completion, replay idempotence, and no-op behavior outside an active bot turn. It validates resulting snapshots against the complete 28-tile inventory and chain/result invariants. These tests are authored but have not yet been executed in Node or CI. As with Remi, this is a serialized local-storage recovery boundary, not a native storage transaction guarantee; physical Android force-stop and storage-failure tests remain required.


## Unified Remi and Gaple recovery regression

A shared end-to-end game-core regression file, `tests/session-recovery-regression.test.mjs`, now composes the real versioned session store, lifecycle coordinator, game-specific snapshot validators, and deterministic bot-turn resolvers. It verifies both games across a save → bot transition → committed checkpoint → cold store recreation → restore → replay sequence. The committed state must restore byte-for-structure equivalently, and replay must be a no-op so cards, dominoes, and Remi match score are not applied twice.

The suite also injects a rejected checkpoint and confirms that the previously committed bot-turn snapshot remains recoverable; the same deterministic resolver then produces the expected next snapshot. Additional cases reject malformed JSON and cross-game validator/envelope combinations, and verify that Remi and Gaple can independently retry after storage failure without crossing their game keys. The new file is automatically included by the existing `tests/*.test.mjs` command.

This is deterministic game-core and storage-driver coverage, not proof of native AsyncStorage durability under abrupt OS process death. Node tests, TypeScript checks, lint, GitHub Actions, and physical Android force-stop/background tests must still be run before the recovery gate is considered passed. Firebase multiplayer remains disabled.


## Recovery stress regression expansion

The unified recovery regression now adds two cross-boundary cases for both local games. First, a failed Gaple background checkpoint must leave the previous committed 28-tile snapshot recoverable; after a cold store recreation, the bot resolver must deterministically produce the same next snapshot and preserve the full tile inventory. Second, Remi foreground persistence and Gaple background checkpointing are issued concurrently through independent lifecycle coordinators sharing one driver. After a cold restart, each game must restore its own exact committed snapshot, and replaying either bot resolver must be a no-op.

These cases extend the earlier Remi failed-checkpoint coverage and game-key isolation checks. They remain deterministic tests against the pure storage driver, not a simulation of Android's native AsyncStorage implementation or operating-system process termination. The new cases are included automatically by `pnpm --filter @nexora/game-core test`. They have been authored and committed but have not been executed in this environment. CI, TypeScript/lint checks, and physical-device recovery testing remain outstanding; Firebase multiplayer stays disabled.
