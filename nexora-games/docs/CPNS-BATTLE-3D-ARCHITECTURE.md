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

The Remi and Gaple screens embed this scene. React Native controls own the game state, while `@nexora/game-core` owns deterministic card/domino validation and bot move selection. 3D mesh taps feed selection state; they do not decide game legality. Remi now has a player/bot draw-discard cycle. Gaple now has a player/bot turn cycle, legal-move selection, draw/pass behavior, and blocked-game winner resolution.

## Performance budget

The first target is mid-range and entry-level Android devices:
- fixed device pixel ratio of 1
- antialiasing disabled
- no real-time shadows or post-processing
- simple box and sphere geometry
- limited light count
- no large GLTF assets until profiling confirms the budget
- keep menus, score, accessibility labels, and controls in React Native

The scene currently uses a subtle continuous idle rotation. Profile frame time, memory, and thermal behavior on physical Android hardware before increasing geometry or effects.

## Next implementation stages

1. Move card and domino objects into reusable 3D components with stable IDs.
2. Add tap/pick interaction and selection feedback to 3D meshes.
3. Add deal, draw, place, discard, and turn animations.
4. Connect visual events to deterministic game-core rules; rendering must never decide game legality.
5. Add opponent seats and bot turns.
6. Add multiplayer synchronization through Firebase after local rules are complete.
7. Add asset loading, sound, haptics, accessibility, and device capability fallback.

## Dependency installation

After changing package manifests, regenerate the workspace lockfile from the repository root:

```bash
cd /workspaces/nexora-lab-studio/nexora-games
pnpm install
pnpm --filter cpns-battle typecheck
pnpm --filter cpns-battle lint
```

For native device testing, create/rebuild the Expo development client after adding `expo-gl`; a previously installed client may not contain the native GL module.
