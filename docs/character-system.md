# ECHO Character & Animation System

## Modular Renderer Architecture

Characters live cleanly decoupled from AI logic via `assets/characters/manifest.json` and `assets/animations/state-machine.json`.

- **Rive Runtime Adapter (`RiveCharacterAdapter.tsx`)**: Loads compiled `.riv` state machines via `@rive-app/react-canvas` and binds `stateIndex`, `speakingAmplitude`, `intensity`, `pointerX`, and `pointerY`.
- **Interactive Vector Rig (`VectorCharacterRig.tsx`)**: Built-in layered anime & spirit SVG/Framer Motion engine supporting all 11 states, involuntary natural blinking, subtle pointer gaze tracking, and waveform-synchronized mouth visemes.
- **Future 3D Slot**: `threeModelUrl` in the manifest reserves the exact extension point for Three.js / React Three Fiber characters without changing backend contracts.

## Supported Animation States (11)

`IDLE`, `LISTENING`, `THINKING`, `SPEAKING`, `HAPPY`, `CONFUSED`, `SURPRISED`, `WORKING`, `NOTIFICATION`, `SLEEPING`, `ERROR`

## Licensing & Prototype IP Notice

- **`anya-forger`** is included strictly as a **private prototype reference** (`isPrototypeIp: true`). Before any public distribution or commercial release, either secure formal licensing from Spy x Family rights holders or switch to original ECHO characters (`echo-lumina`, `atlas-pulse`).
