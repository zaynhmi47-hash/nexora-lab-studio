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

The Remi and Gaple screens embed this scene. React Native controls own the game state, while `@nexora/game-core` owns deterministic card/domino validation and bot move selection. 3D mesh taps feed selection state; they do not decide game legality. Remi now supports SET/RUN validation, meld planning, player meld laydown, meld display in the 3D table, deadwood calculation, score comparison, taking the visible discard when it improves the bot hand, and a bot discard choice based on meld coverage/deadwood/potential. Gaple now has a player/bot turn cycle, legal-move selection, draw/pass behavior, and blocked-game winner resolution. Each stable-ID piece now animates independently, with action context supplied by the local screen (`deal`, `draw`, `player-play`, `opponent-play`, or `discard`): new hand pieces enter from above/front, while newly placed dominoes and newly discarded cards travel from the player-side area toward the table center. Position changes use a short cubic-eased interpolation with a small arc; selection lift is local to the selected piece. Animation is presentation-only and cannot mutate game state.

## Performance budget

The first target is mid-range and entry-level Android devices:
- fixed device pixel ratio of 1
- antialiasing disabled
- no real-time shadows or post-processing
- simple box and sphere geometry
- limited light count
- no large GLTF assets until profiling confirms the budget
- keep menus, score, accessibility labels, and controls in React Native

The scene maps each player's hand (up to 12 visible pieces), the opponent's concealed hand (up to 10 visual backs), and live table state to stable game IDs. Opponent faces and values are never passed into the renderer; only the hand count is exposed. Two seat rings indicate whose local turn is active. This is presentation-only: local React Native state remains authoritative, and no multiplayer transport is implemented yet. Gaple tiles carry pip values into 3D dot geometry; up to nine chain tiles render across the center table. Remi cards carry suit color accents; the three newest discards render as a compact stack. Player pieces sit in the foreground and table pieces in the center, while accessible React Native controls remain synchronized with the same game state. Taps return the original game ID, so selection does not depend on array position. The scene avoids whole-table movement; motion is attached to individual keyed pieces so unrelated cards and dominoes remain still. Profile frame time, memory, and thermal behavior on physical Android hardware before increasing geometry or effects.

## Next implementation stages

1. Tune action trajectories and turn-transition feedback after physical-device profiling.
2. Add face-value typography and per-object deal, draw, place, and discard trajectories.
3. Complete standard Remi rules, meld laydown, scoring, and bot strategy.
4. Complete Gaple rule variants, draw-until-playable behavior, and scoring validation.
6. Complete standard Remi rules, meld laydown, scoring, and bot strategy.
7. Complete Gaple rule variants, draw-until-playable behavior, and scoring validation.
8. Add a game result/replay flow.
9. Add multiplayer synchronization through Firebase after local rules are complete.
10. Add asset loading, sound, haptics, accessibility, and device capability fallback.

## Dependency installation

After changing package manifests, regenerate the workspace lockfile from the repository root:

```bash
cd /workspaces/nexora-lab-studio/nexora-games
pnpm install
pnpm --filter cpns-battle typecheck
pnpm --filter cpns-battle lint
```

For native device testing, create/rebuild the Expo development client after adding `expo-gl`; a previously installed client may not contain the native GL module.
