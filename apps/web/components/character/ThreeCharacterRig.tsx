"use client";

import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { AnimationState } from "@/services/api";

export interface ThreeCharacterRigProps {
  slug: string;
  modelUrl?: string | null;
  state: AnimationState;
  speakingAmplitude: number;
  intensityScale: number;
  palette?: Record<string, string>;
  appearanceConfig?: Record<string, unknown>;
  size?: number;
  fallback: React.ReactNode;
}

/**
 * Interactive 3D Three.js Avatar for Official Male ECHO Companion:
 * - Layered dark black/navy anime hair with violet-blue highlights
 * - Expressive violet-blue eyes, natural blinking, pointer gaze & animated brows
 * - Oversized black techwear hoodie, glowing electric-blue E emblem, neck headphones & pendant
 * - Optional external .glb/.gltf model loader with morphTarget lip-sync support
 */
export function ThreeCharacterRig({
  slug,
  modelUrl,
  state,
  speakingAmplitude,
  intensityScale,
  palette = {},
  appearanceConfig = {},
  size = 240,
  fallback,
}: ThreeCharacterRigProps) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const [webglFailed, setWebglFailed] = useState(false);

  const liveRef = useRef({
    state,
    speakingAmplitude,
    intensityScale,
    pointerX: 0,
    pointerY: 0,
  });

  useEffect(() => {
    liveRef.current.state = state;
    liveRef.current.speakingAmplitude = speakingAmplitude;
    liveRef.current.intensityScale = intensityScale;
  }, [state, speakingAmplitude, intensityScale]);

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      liveRef.current.pointerX = (e.clientX / window.innerWidth - 0.5) * 2;
      liveRef.current.pointerY = (e.clientY / window.innerHeight - 0.5) * 2;
    };
    window.addEventListener("mousemove", onMove, { passive: true });
    return () => window.removeEventListener("mousemove", onMove);
  }, []);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer | null = null;
    try {
      renderer = new THREE.WebGLRenderer({
        alpha: true,
        antialias: true,
        powerPreference: "high-performance",
      });
    } catch {
      const id = setTimeout(() => setWebglFailed(true), 0);
      return () => clearTimeout(id);
    }

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    renderer.setPixelRatio(dpr);
    renderer.setSize(size, size);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(33, 1, 0.1, 50);
    camera.position.set(0, 0.16, 3.75);

    // Moody cyberpunk lighting matching official ECHO artwork
    const hemi = new THREE.HemisphereLight(0xdbeafe, 0x090d1a, 1.35);
    scene.add(hemi);
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.35);
    keyLight.position.set(2.0, 2.8, 3.4);
    scene.add(keyLight);
    const electricBlueRim = new THREE.PointLight(0x38bdf8, 2.8, 12);
    electricBlueRim.position.set(-1.9, 1.2, -1.0);
    scene.add(electricBlueRim);
    const violetFill = new THREE.PointLight(0x6366f1, 2.0, 10);
    violetFill.position.set(1.8, -0.3, 1.6);
    scene.add(violetFill);

    const rootGroup = new THREE.Group();
    scene.add(rootGroup);

    const outfitTheme = String(appearanceConfig.outfitTheme || "cyber-hoodie");
    const auraChoice = String(appearanceConfig.auraGlow || "electric-blue");
    const showGear = appearanceConfig.hairOrnaments !== false;

    const hairPrimaryHex = palette.hairPrimary || "#111629";
    const hairHighlightHex = palette.hairHighlight || "#3730A3";
    const irisHex = palette.eyeIris || "#5B6CFA";
    const accentHex =
      auraChoice === "violet-pulse"
        ? "#8B5CF6"
        : palette.accentGlow || "#38BDF8";
    const hoodieHex =
      outfitTheme === "midnight-stealth"
        ? "#080B14"
        : outfitTheme === "violet-overdrive"
        ? "#131229"
        : palette.outfitPrimary || "#0D101B";

    const geometries: THREE.BufferGeometry[] = [];
    const materials: THREE.Material[] = [];
    const trackGeo = <T extends THREE.BufferGeometry>(g: T): T => {
      geometries.push(g);
      return g;
    };
    const trackMat = <T extends THREE.Material>(m: T): T => {
      materials.push(m);
      return m;
    };

    const avatarGroup = new THREE.Group();
    rootGroup.add(avatarGroup);

    const headPivot = new THREE.Group();
    headPivot.position.y = 0.28;
    avatarGroup.add(headPivot);

    const skinMat = trackMat(
      new THREE.MeshStandardMaterial({ color: 0xfbe5d6, roughness: 0.52, metalness: 0.04 })
    );
    const hairMat = trackMat(
      new THREE.MeshStandardMaterial({ color: new THREE.Color(hairPrimaryHex), roughness: 0.42, metalness: 0.2 })
    );
    const hairTipMat = trackMat(
      new THREE.MeshStandardMaterial({
        color: new THREE.Color(hairHighlightHex),
        emissive: new THREE.Color("#312E81"),
        emissiveIntensity: 0.35,
        roughness: 0.38,
      })
    );
    const hoodieMat = trackMat(
      new THREE.MeshStandardMaterial({ color: new THREE.Color(hoodieHex), roughness: 0.65, metalness: 0.12 })
    );
    const glowBlueMat = trackMat(
      new THREE.MeshStandardMaterial({
        color: new THREE.Color(accentHex),
        emissive: new THREE.Color(accentHex),
        emissiveIntensity: 1.0,
        roughness: 0.2,
      })
    );
    const metalDarkMat = trackMat(
      new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.3, metalness: 0.75 })
    );
    const irisMat = trackMat(
      new THREE.MeshStandardMaterial({
        color: new THREE.Color(irisHex),
        emissive: new THREE.Color("#38BDF8"),
        emissiveIntensity: 0.55,
        roughness: 0.2,
      })
    );
    const scleraMat = trackMat(new THREE.MeshBasicMaterial({ color: 0xf8fafc }));
    const browMat = trackMat(new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.5 }));
    const mouthMat = trackMat(
      new THREE.MeshStandardMaterial({ color: 0xb94a5e, roughness: 0.4 })
    );

    // Oversized futuristic black hoodie torso + lifted hood collar
    const torso = new THREE.Mesh(
      trackGeo(new THREE.CylinderGeometry(0.32, 0.45, 0.64, 24)),
      hoodieMat
    );
    torso.position.y = -0.52;
    avatarGroup.add(torso);

    const hoodCollar = new THREE.Mesh(
      trackGeo(new THREE.TorusGeometry(0.34, 0.095, 14, 32)),
      hoodieMat
    );
    hoodCollar.rotation.x = Math.PI / 2 - 0.18;
    hoodCollar.position.set(0, -0.22, -0.02);
    avatarGroup.add(hoodCollar);

    // Electric-blue neon stripes on hoodie collar & shoulders
    const neonTrim = new THREE.Mesh(
      trackGeo(new THREE.TorusGeometry(0.355, 0.014, 8, 40)),
      glowBlueMat
    );
    neonTrim.rotation.x = Math.PI / 2 - 0.18;
    neonTrim.position.set(0, -0.2, 0.01);
    avatarGroup.add(neonTrim);

    // Neck
    const neck = new THREE.Mesh(
      trackGeo(new THREE.CylinderGeometry(0.115, 0.13, 0.24, 16)),
      skinMat
    );
    neck.position.y = -0.13;
    avatarGroup.add(neck);

    // Headphones & Pendant ("E" identity gear)
    if (showGear) {
      const hpArc = new THREE.Mesh(
        trackGeo(new THREE.TorusGeometry(0.24, 0.025, 10, 28, Math.PI * 1.15)),
        metalDarkMat
      );
      hpArc.rotation.x = Math.PI / 2 + 0.35;
      hpArc.rotation.z = -Math.PI * 0.08;
      hpArc.position.set(0, -0.17, 0.06);
      avatarGroup.add(hpArc);

      for (const side of [-1, 1]) {
        const cup = new THREE.Mesh(
          trackGeo(new THREE.CylinderGeometry(0.095, 0.095, 0.065, 18)),
          metalDarkMat
        );
        cup.rotation.z = Math.PI / 2;
        cup.rotation.y = side * 0.35;
        cup.position.set(side * 0.22, -0.18, 0.22);
        avatarGroup.add(cup);

        const cupRing = new THREE.Mesh(
          trackGeo(new THREE.TorusGeometry(0.068, 0.012, 8, 24)),
          glowBlueMat
        );
        cupRing.rotation.y = Math.PI / 2 + side * 0.35;
        cupRing.position.set(side * 0.255, -0.18, 0.225);
        avatarGroup.add(cupRing);
      }

      // Silver chain + illuminated E pendant
      const pendant = new THREE.Mesh(
        trackGeo(new THREE.BoxGeometry(0.08, 0.11, 0.025)),
        glowBlueMat
      );
      pendant.position.set(0, -0.34, 0.37);
      avatarGroup.add(pendant);
    }

    // Male Anime Head & Slightly Tapered Chin
    const cranium = new THREE.Mesh(
      trackGeo(new THREE.SphereGeometry(0.5, 28, 24)),
      skinMat
    );
    cranium.scale.set(0.96, 1.04, 0.94);
    headPivot.add(cranium);

    const jaw = new THREE.Mesh(
      trackGeo(new THREE.ConeGeometry(0.36, 0.36, 20)),
      skinMat
    );
    jaw.rotation.x = Math.PI;
    jaw.position.set(0, -0.31, 0.05);
    jaw.scale.set(1.05, 0.9, 0.92);
    headPivot.add(jaw);

    // Dark Black/Navy Layered Messy Anime Hair with Violet-Blue Spikes
    const hairBack = new THREE.Mesh(
      trackGeo(new THREE.SphereGeometry(0.555, 24, 20, 0, Math.PI * 2, 0, Math.PI * 0.68)),
      hairMat
    );
    hairBack.rotation.x = -0.32;
    hairBack.position.set(0, 0.07, -0.04);
    headPivot.add(hairBack);

    const lockConfigs = [
      { x: -0.32, y: 0.34, z: 0.36, rx: 0.35, rz: 0.28, s: 0.95, tip: true },
      { x: -0.14, y: 0.36, z: 0.43, rx: 0.28, rz: 0.12, s: 1.05, tip: false },
      { x: 0.04, y: 0.35, z: 0.45, rx: 0.26, rz: -0.08, s: 1.1, tip: true },
      { x: 0.22, y: 0.34, z: 0.41, rx: 0.3, rz: -0.22, s: 0.98, tip: false },
      { x: 0.36, y: 0.3, z: 0.32, rx: 0.34, rz: -0.35, s: 0.92, tip: true },
      { x: -0.46, y: 0.14, z: 0.12, rx: 0.1, rz: 0.38, s: 1.15, tip: false },
      { x: 0.46, y: 0.14, z: 0.12, rx: 0.1, rz: -0.38, s: 1.15, tip: true },
      { x: -0.18, y: 0.56, z: -0.05, rx: -0.25, rz: 0.42, s: 1.0, tip: true },
      { x: 0.18, y: 0.58, z: -0.02, rx: -0.2, rz: -0.38, s: 1.08, tip: false },
    ];
    for (const lc of lockConfigs) {
      const spike = new THREE.Mesh(
        trackGeo(new THREE.ConeGeometry(0.13 * lc.s, 0.44 * lc.s, 8)),
        lc.tip ? hairTipMat : hairMat
      );
      spike.position.set(lc.x, lc.y, lc.z);
      spike.rotation.set(Math.PI + lc.rx, 0, lc.rz);
      headPivot.add(spike);
    }

    // Expressive Violet-Blue Anime Eyes + Brows
    const createEye = (side: number) => {
      const group = new THREE.Group();
      group.position.set(side * 0.185, 0.01, 0.445);

      const sclera = new THREE.Mesh(
        trackGeo(new THREE.SphereGeometry(0.096, 16, 14)),
        scleraMat
      );
      sclera.scale.set(1.08, 0.88, 0.36);
      group.add(sclera);

      const iris = new THREE.Mesh(
        trackGeo(new THREE.SphereGeometry(0.06, 16, 14)),
        irisMat
      );
      iris.scale.set(1.0, 1.02, 0.44);
      iris.position.z = 0.024;
      group.add(iris);

      const sparkle = new THREE.Mesh(
        trackGeo(new THREE.SphereGeometry(0.02, 8, 8)),
        scleraMat
      );
      sparkle.position.set(0.022, 0.025, 0.048);
      group.add(sparkle);

      const brow = new THREE.Mesh(
        trackGeo(new THREE.BoxGeometry(0.17, 0.022, 0.025)),
        browMat
      );
      brow.position.set(0, 0.125, 0.02);
      group.add(brow);

      headPivot.add(group);
      return { group, iris, brow };
    };
    const leftEye = createEye(-1);
    const rightEye = createEye(1);

    // Lip-sync Mouth
    const mouth = new THREE.Mesh(
      trackGeo(new THREE.SphereGeometry(0.062, 14, 10)),
      mouthMat
    );
    mouth.position.set(0, -0.23, 0.435);
    mouth.scale.set(1.25, 0.22, 0.42);
    headPivot.add(mouth);

    // Floating Companion Mini-Orb (from top-center of ECHO reference sheet!)
    const orbGroup = new THREE.Group();
    orbGroup.position.set(0.74, 0.62, 0.15);
    const orbBody = new THREE.Mesh(
      trackGeo(new THREE.SphereGeometry(0.13, 18, 16)),
      metalDarkMat
    );
    orbGroup.add(orbBody);
    const orbVisor = new THREE.Mesh(
      trackGeo(new THREE.SphereGeometry(0.095, 16, 12)),
      glowBlueMat
    );
    orbVisor.position.z = 0.055;
    orbGroup.add(orbVisor);
    for (const side of [-1, 1]) {
      const ear = new THREE.Mesh(
        trackGeo(new THREE.ConeGeometry(0.045, 0.09, 6)),
        glowBlueMat
      );
      ear.position.set(side * 0.09, 0.12, 0);
      ear.rotation.z = -side * 0.3;
      orbGroup.add(ear);
    }
    if (showGear) {
      rootGroup.add(orbGroup);
    }

    // Subtle Futuristic Cyberpunk Halo Ring
    const haloMat = trackMat(
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(accentHex),
        transparent: true,
        opacity: auraChoice === "none" ? 0 : 0.45,
      })
    );
    const haloRing = new THREE.Mesh(
      trackGeo(new THREE.TorusGeometry(0.94, 0.014, 8, 64)),
      haloMat
    );
    haloRing.rotation.x = Math.PI / 2 - 0.25;
    haloRing.position.y = -0.14;
    rootGroup.add(haloRing);

    // Optional External Blender GLB/GLTF Avatar Drop-In
    let gltfRoot: THREE.Object3D | null = null;
    const morphMeshes: Array<{ mesh: THREE.Mesh; dict: Record<string, number> }> = [];

    if (modelUrl && /\.(glb|gltf)(\?.*)?$/i.test(modelUrl)) {
      const loader = new GLTFLoader();
      loader.load(
        modelUrl,
        (gltf) => {
          gltfRoot = gltf.scene;
          const box = new THREE.Box3().setFromObject(gltfRoot);
          const center = box.getCenter(new THREE.Vector3());
          const dim = box.getSize(new THREE.Vector3()).length() || 1;
          const fitScale = 2.05 / dim;
          gltfRoot.scale.setScalar(fitScale);
          gltfRoot.position.sub(center.multiplyScalar(fitScale));
          gltfRoot.traverse((obj) => {
            if (obj instanceof THREE.Mesh && obj.morphTargetDictionary && obj.morphTargetInfluences) {
              morphMeshes.push({ mesh: obj, dict: obj.morphTargetDictionary });
            }
          });
          avatarGroup.visible = false;
          rootGroup.add(gltfRoot);
        },
        undefined,
        () => {
          avatarGroup.visible = true;
        }
      );
    }

    let rafId = 0;
    let blinkTimer = 0;
    let nextBlink = 3.2;
    let prevTime = performance.now();

    const animate = (now: number) => {
      rafId = requestAnimationFrame(animate);
      const dt = Math.min(0.05, (now - prevTime) / 1000);
      prevTime = now;
      const t = now * 0.001;

      const cur = liveRef.current;
      const scale = cur.intensityScale;
      const st = cur.state;
      const isSleeping = st === "SLEEPING" || st === "SLEEP" || st === "SLEEPY";
      const isHappy = st === "HAPPY" || st === "EXCITED" || st === "LAUGHING";
      const isActiveWork = st === "WORKING" || st === "EXECUTING" || st === "FOCUSED";

      // Blink cadence
      blinkTimer += dt;
      let blinkFactor = 0;
      if (isSleeping) {
        blinkFactor = 0.92;
      } else if (blinkTimer >= nextBlink) {
        const blinkPos = blinkTimer - nextBlink;
        if (blinkPos < 0.14) {
          blinkFactor = Math.sin((blinkPos / 0.14) * Math.PI);
        } else {
          blinkTimer = 0;
          nextBlink = 2.9 + Math.random() * 2.6;
        }
      }

      // Breathing & bob
      const floatSpeed = isHappy ? 3.1 : isSleeping ? 0.9 : 1.75;
      const floatAmp = (isSleeping ? 0.022 : 0.045) * scale;
      rootGroup.position.y = Math.sin(t * floatSpeed) * floatAmp;

      // Head tilt / nod & eye gaze
      let targetTiltZ = 0;
      let targetPitchX = cur.pointerY * 0.12 * scale;
      const targetYawY = cur.pointerX * 0.22 * scale;

      if (st === "THINKING" || st === "CURIOUS") {
        targetTiltZ = 0.15 * scale;
        targetPitchX = -0.08 * scale;
      } else if (st === "LISTENING") {
        targetPitchX = 0.07 * scale;
      } else if (st === "CONFUSED") {
        targetTiltZ = -0.18 * scale;
      } else if (st === "SAD") {
        targetPitchX = 0.14 * scale;
      } else if (st === "SPEAKING") {
        targetPitchX += Math.sin(t * 7.5) * 0.04 * scale;
      } else if (isSleeping) {
        targetPitchX = 0.16;
      }

      headPivot.rotation.z += (targetTiltZ - headPivot.rotation.z) * 0.12;
      headPivot.rotation.x += (targetPitchX - headPivot.rotation.x) * 0.12;
      headPivot.rotation.y += (targetYawY - headPivot.rotation.y) * 0.12;

      // Eye squint / widen & expressive eyebrows
      const eyeScaleY = isHappy
        ? 0.34
        : st === "SURPRISED"
        ? 1.18
        : Math.max(0.08, 1.0 - blinkFactor * 0.92);
      leftEye.group.scale.y = eyeScaleY;
      rightEye.group.scale.y = eyeScaleY;

      const browAngle =
        st === "SERIOUS" || st === "FOCUSED" || st === "ERROR"
          ? -0.25
          : st === "SAD" || st === "CONFUSED"
          ? 0.22
          : isHappy || st === "SURPRISED"
          ? 0.1
          : -0.04;
      leftEye.brow.rotation.z = browAngle;
      rightEye.brow.rotation.z = -browAngle;

      const gx = cur.pointerX * 0.02;
      const gy = -cur.pointerY * 0.02;
      leftEye.iris.position.set(gx, gy, 0.024);
      rightEye.iris.position.set(gx, gy, 0.024);

      // Audio-reactive lip-sync + expression mouth curvature
      const amp =
        st === "SPEAKING"
          ? Math.max(cur.speakingAmplitude, 0.24 + Math.abs(Math.sin(t * 14)) * 0.45)
          : st === "LAUGHING"
          ? 0.55
          : 0;
      const mouthOpenY = st === "SURPRISED" ? 0.95 : 0.18 + amp * 1.1;
      const mouthWideX = isHappy ? 1.55 : st === "SAD" ? 0.9 : 1.18 + amp * 0.22;
      mouth.scale.set(mouthWideX, mouthOpenY, 0.42);

      // Floating Cyber Mini-Orb animation
      orbGroup.position.y = 0.62 + Math.sin(t * 2.6) * 0.07;
      orbGroup.rotation.y = Math.sin(t * 1.1) * 0.25;
      orbGroup.visible =
        showGear && (isActiveWork || st === "THINKING" || st === "CURIOUS" || st === "NOTIFICATION" || isHappy);

      // State halo color
      const haloColorHex =
        st === "ERROR"
          ? "#F43F5E"
          : isActiveWork
          ? "#38BDF8"
          : isHappy
          ? "#10B981"
          : st === "NOTIFICATION"
          ? "#8B5CF6"
          : accentHex;
      haloMat.color.set(haloColorHex);
      haloMat.opacity = auraChoice === "none" ? 0 : isSleeping ? 0.16 : 0.48;
      haloRing.rotation.z += dt * (isActiveWork || st === "THINKING" ? 1.8 : 0.45);

      if (gltfRoot && morphMeshes.length) {
        gltfRoot.rotation.y += (targetYawY * 0.6 - gltfRoot.rotation.y) * 0.1;
        for (const item of morphMeshes) {
          const infl = item.mesh.morphTargetInfluences!;
          for (const key of ["mouthOpen", "jawOpen", "viseme_aa", "aa"]) {
            if (key in item.dict) infl[item.dict[key]] = amp;
          }
          for (const key of ["blink", "eyesClosed", "Blink"]) {
            if (key in item.dict) infl[item.dict[key]] = blinkFactor;
          }
        }
      }

      renderer!.render(scene, camera);
    };

    rafId = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(rafId);
      geometries.forEach((g) => g.dispose());
      materials.forEach((m) => m.dispose());
      renderer?.dispose();
      if (container.contains(renderer?.domElement || null)) {
        container.removeChild(renderer!.domElement);
      }
    };
  }, [slug, modelUrl, size, appearanceConfig, palette]);

  if (webglFailed) {
    return <>{fallback}</>;
  }

  return (
    <div
      ref={mountRef}
      style={{ width: size, height: size }}
      className="relative flex items-center justify-center select-none"
      aria-label="Interactive 3D male ECHO companion"
    />
  );
}
