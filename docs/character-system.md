# ECHO Character & Animation System

## Authoritative Male ECHO Identity

ECHO's single official character (`echo` in `assets/characters/manifest.json`) is the original male anime cyberpunk AI companion defined by `assets/characters/echo/reference.jpg` and `apps/web/public/characters/echo-reference.jpg`:

- **Appearance**: Dark black/midnight-navy layered tousled hair with subtle violet-blue highlights, expressive violet-blue eyes, oversized black techwear hoodie with glowing electric-blue accents and illuminated `"E"` emblem, matching neck headphones with glowing `"E"` earcups, silver chain `"E"` pendant, and companion mini-orb.
- **Modular Render Engines (`CharacterRenderer.tsx`)**:
  - **Interactive 3D (`ThreeCharacterRig.tsx`)**: Real-time Three.js WebGL character with natural blinking, pointer gaze tracking, eyebrow/mouth expression choreography, audio-reactive lip-sync, and optional drop-in `.glb`/`.gltf` skeletal/morph-target models via `GLTFLoader`.
  - **Interactive 2D Rig (`VectorCharacterRig.tsx`)**: Crisp Framer Motion + SVG anime character rig mirroring the exact male ECHO design for lightweight auth/companion/fallback surfaces.
  - **Rive Adapter (`RiveCharacterAdapter.tsx`)**: Optional `.riv` state-machine binding via `@rive-app/react-canvas`.
  - **Reference Sheet View**: Displays the authoritative ECHO character portrait cleanly.

## Supported Animation & Expression States

`IDLE`, `LISTENING`, `THINKING`, `SPEAKING`, `EXECUTING`, `WORKING`, `HAPPY`, `EXCITED`, `CURIOUS`, `CONFUSED`, `SURPRISED`, `SERIOUS`, `FOCUSED`, `SAD`, `LAUGHING`, `NOTIFICATION`, `SLEEPING`, `SLEEPY`, `ERROR`

## Intellectual Property

All legacy prototype references have been completely removed. The male **ECHO** visual identity and character assets belong strictly to PROJECT ECHO.
