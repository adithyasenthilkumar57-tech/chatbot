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
 * Lightweight 3D Neural Resonance Entity ("ECHO Core").
 * Uses precision faceted geometry, gyroscopic orbital rings, and responsive acoustic modulation
 * across Idle, Listening, Thinking, Speaking, Working, and Error states, with automatic WebGL fallback.
 */
export function ThreeCharacterRig({
  modelUrl,
  state,
  speakingAmplitude,
  intensityScale,
  appearanceConfig = {},
  size = 200,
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
      if (window.innerWidth > 0 && window.innerHeight > 0) {
        liveRef.current.pointerX = (e.clientX / window.innerWidth - 0.5) * 2;
        liveRef.current.pointerY = (e.clientY / window.innerHeight - 0.5) * 2;
      }
    };
    window.addEventListener("mousemove", onMove, { passive: true });
    return () => window.removeEventListener("mousemove", onMove);
  }, []);

  const auraGlowKey = String(appearanceConfig?.auraGlow || "ice-cyan");
  const outfitThemeKey = String(appearanceConfig?.outfitTheme || "neural-lattice");
  const ringsEnabled = appearanceConfig?.hairOrnaments !== false;

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;
    let disposed = false;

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
    const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 40);
    camera.position.set(0, 0, 3.6);

    const hemi = new THREE.HemisphereLight(0xe0f2fe, 0x090b10, 1.15);
    scene.add(hemi);

    const keyLight = new THREE.DirectionalLight(0xffffff, 1.4);
    keyLight.position.set(2.4, 2.8, 3.2);
    scene.add(keyLight);

    const rimLight = new THREE.PointLight(0x38bdf8, 2.4, 10);
    rimLight.position.set(-2.0, 1.4, -1.2);
    scene.add(rimLight);

    const rootGroup = new THREE.Group();
    scene.add(rootGroup);

    const auraChoice = auraGlowKey;
    const coreStyle = outfitThemeKey;
    const showRings = ringsEnabled;

    const baseAccentHex =
      auraChoice === "indigo-pulse"
        ? 0x6366f1
        : auraChoice === "silver-slate"
        ? 0x94a3b8
        : 0x38bdf8;

    const disposableGeos: THREE.BufferGeometry[] = [];
    const disposableMats: THREE.Material[] = [];

    // 1. Inner metallic core sphere
    const innerGeo =
      coreStyle === "monolith-shell"
        ? new THREE.OctahedronGeometry(0.48, 1)
        : new THREE.IcosahedronGeometry(0.45, 2);
    const innerMat = new THREE.MeshStandardMaterial({
      color: 0x111521,
      metalness: 0.65,
      roughness: 0.25,
      emissive: new THREE.Color(baseAccentHex),
      emissiveIntensity: 0.35,
    });
    const innerCore = new THREE.Mesh(innerGeo, innerMat);
    rootGroup.add(innerCore);
    disposableGeos.push(innerGeo);
    disposableMats.push(innerMat);

    // 2. Faceted outer crystalline wireframe lattice
    const latticeGeo = new THREE.IcosahedronGeometry(0.66, 1);
    const latticeMat = new THREE.MeshBasicMaterial({
      color: baseAccentHex,
      wireframe: true,
      transparent: true,
      opacity: 0.36,
    });
    const outerLattice = new THREE.Mesh(latticeGeo, latticeMat);
    rootGroup.add(outerLattice);
    disposableGeos.push(latticeGeo);
    disposableMats.push(latticeMat);

    // 3. Precision concentric orbital rings
    const ringMatA = new THREE.MeshBasicMaterial({
      color: baseAccentHex,
      transparent: true,
      opacity: 0.55,
    });
    const ringMatB = new THREE.MeshBasicMaterial({
      color: 0x6366f1,
      transparent: true,
      opacity: 0.42,
    });
    const ringMatC = new THREE.MeshBasicMaterial({
      color: 0xe2e8f0,
      transparent: true,
      opacity: 0.22,
    });
    disposableMats.push(ringMatA, ringMatB, ringMatC);

    const ringGeoA = new THREE.TorusGeometry(0.84, 0.0085, 16, 72);
    const ringGeoB = new THREE.TorusGeometry(0.96, 0.007, 16, 72);
    const ringGeoC = new THREE.TorusGeometry(1.08, 0.0055, 16, 72);
    disposableGeos.push(ringGeoA, ringGeoB, ringGeoC);

    const ringA = new THREE.Mesh(ringGeoA, ringMatA);
    ringA.rotation.set(0.55, 0.25, 0);
    const ringB = new THREE.Mesh(ringGeoB, ringMatB);
    ringB.rotation.set(-0.45, 0.7, 0.2);
    const ringC = new THREE.Mesh(ringGeoC, ringMatC);
    ringC.rotation.set(Math.PI / 2.2, 0.1, 0);

    if (showRings) {
      rootGroup.add(ringA, ringB, ringC);
    }

    // 4. Lightweight ambient micro-particle shell (72 vertices)
    const particleCount = 72;
    const positions = new Float32Array(particleCount * 3);
    for (let i = 0; i < particleCount; i++) {
      const phi = Math.acos(1 - (2 * (i + 0.5)) / particleCount);
      const theta = Math.PI * (1 + Math.sqrt(5)) * i;
      const r = 0.78 + (i % 3) * 0.14;
      positions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
      positions[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta);
      positions[i * 3 + 2] = r * Math.cos(phi);
    }
    const ptsGeo = new THREE.BufferGeometry();
    ptsGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    const ptsMat = new THREE.PointsMaterial({
      color: baseAccentHex,
      size: 0.022,
      transparent: true,
      opacity: 0.55,
    });
    const particles = new THREE.Points(ptsGeo, ptsMat);
    rootGroup.add(particles);
    disposableGeos.push(ptsGeo);
    disposableMats.push(ptsMat);

    // Optional external GLB/GLTF override if a model URL is supplied
    if (modelUrl && (modelUrl.endsWith(".glb") || modelUrl.endsWith(".gltf"))) {
      const loader = new GLTFLoader();
      loader.load(
        modelUrl,
        (gltf) => {
          if (disposed) return;
          rootGroup.clear();
          gltf.scene.scale.setScalar(1.1);
          rootGroup.add(gltf.scene);
        },
        undefined,
        () => {
          if (!disposed) setWebglFailed(true);
        }
      );
    }

    const clock = new THREE.Clock();
    let rafId = 0;
    let smoothedScale = 1;
    let smoothedGlow = 0.35;

    const animate = () => {
      rafId = requestAnimationFrame(animate);
      const t = clock.getElapsedTime();
      const { state: st, speakingAmplitude: amp, intensityScale: isc, pointerX, pointerY } =
        liveRef.current;

      const isSpeaking = st === "SPEAKING";
      const isListening = st === "LISTENING";
      const isThinking = st === "THINKING";
      const isWorking = st === "WORKING" || st === "EXECUTING" || st === "FOCUSED";
      const isError = st === "ERROR";
      const isSleep = st === "SLEEPING" || st === "SLEEP" || st === "SLEEPY";

      // State color modulation
      const targetColor = isError
        ? new THREE.Color(0xf43f5e)
        : isThinking || isWorking
        ? new THREE.Color(0x6366f1)
        : isSleep
        ? new THREE.Color(0x475569)
        : new THREE.Color(baseAccentHex);

      innerMat.emissive.lerp(targetColor, 0.08);
      latticeMat.color.lerp(targetColor, 0.08);
      ringMatA.color.lerp(targetColor, 0.08);
      ptsMat.color.lerp(targetColor, 0.08);

      // Responsive breathing & acoustic pulse
      let targetScale = 1 + Math.sin(t * 1.4) * 0.025 * isc;
      let targetGlow = 0.32;
      let speedMul = 0.35;

      if (isListening) {
        targetScale = 0.94 + Math.sin(t * 4.5) * 0.03 + amp * 0.14;
        targetGlow = 0.65;
        speedMul = 0.85;
      } else if (isThinking) {
        targetScale = 1 + Math.sin(t * 2.8) * 0.04;
        targetGlow = 0.55;
        speedMul = 1.6;
      } else if (isSpeaking) {
        const wave = amp > 0.02 ? amp : (Math.sin(t * 9.0) + 1) * 0.18;
        targetScale = 1 + wave * 0.18 * isc;
        targetGlow = 0.55 + wave * 0.65;
        speedMul = 1.1;
      } else if (isWorking) {
        targetScale = 1 + Math.sin(t * 3.2) * 0.03;
        targetGlow = 0.6;
        speedMul = 2.0;
      } else if (isError) {
        targetScale = 0.98 + Math.sin(t * 6.0) * 0.025;
        targetGlow = 0.72;
        speedMul = 0.15;
      } else if (isSleep) {
        targetScale = 0.9;
        targetGlow = 0.12;
        speedMul = 0.08;
      }

      smoothedScale += (targetScale - smoothedScale) * 0.14;
      smoothedGlow += (targetGlow - smoothedGlow) * 0.14;

      innerCore.scale.setScalar(smoothedScale);
      innerMat.emissiveIntensity = smoothedGlow;
      outerLattice.scale.setScalar(1 + (smoothedScale - 1) * 0.55);

      const dt = 0.016 * speedMul * isc;
      innerCore.rotation.y += dt * 0.8;
      outerLattice.rotation.y -= dt * 0.55;
      outerLattice.rotation.x += dt * 0.25;
      particles.rotation.y += dt * 0.3;

      ringA.rotation.z += dt * 0.9;
      ringA.rotation.x = 0.55 + Math.sin(t * 0.6) * 0.08;
      ringB.rotation.z -= dt * 0.65;
      ringC.rotation.y += dt * 0.45;

      // Gentle cursor tracking tilt
      rootGroup.rotation.y += (pointerX * 0.24 - rootGroup.rotation.y) * 0.05;
      rootGroup.rotation.x += (pointerY * 0.18 - rootGroup.rotation.x) * 0.05;

      renderer?.render(scene, camera);
    };

    animate();

    return () => {
      disposed = true;
      cancelAnimationFrame(rafId);
      disposableGeos.forEach((g) => g.dispose());
      disposableMats.forEach((m) => m.dispose());
      if (renderer) {
        renderer.domElement.remove();
        renderer.dispose();
        renderer.forceContextLoss();
      }
    };
  }, [size, modelUrl, auraGlowKey, outfitThemeKey, ringsEnabled]);

  if (webglFailed) {
    return <>{fallback}</>;
  }

  return (
    <div
      ref={mountRef}
      style={{ width: size, height: size }}
      className="relative flex items-center justify-center select-none"
      aria-label={`ECHO 3D core visual indicator (${state})`}
    />
  );
}
