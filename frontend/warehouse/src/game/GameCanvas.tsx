import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { Physics } from '@react-three/rapier';
import { Suspense, useEffect, useRef } from 'react';
import * as THREE from 'three';
import { config } from '../config';
import { useGameStore } from '../state/gameStore';
import { WarehouseZones } from '../warehouse/WarehouseZones';
import { ThirdPersonCamera } from './camera/ThirdPersonCamera';
import { input, lockPointer } from './core/input';
import { StaticMerge } from './core/StaticMerge';
import { playerRuntime } from './core/runtime';
import { InteractionSystem } from './interaction/InteractionSystem';
import { BalanceSystem } from './work/BalanceSystem';
import { WorkMarker } from './work/WorkMarker';
import { NpcLayer } from './npc/NpcLayer';
import { Player } from './player/Player';
import { Building, Ceiling } from './world/Building';
import { zoneAt } from './world/layout';
import { Lighting, SKY_COLOR } from './world/Lighting';
import { Signs } from './world/Signs';
import { WorldColliders } from './world/WorldColliders';

/** Tracks the zone the player stands in (HUD banner + onboarding tasks). */
function ZoneTracker() {
  const acc = useRef(0);
  useFrame((_, dt) => {
    acc.current += dt;
    if (acc.current < 0.25) return;
    acc.current = 0;
    if (useGameStore.getState().phase === 'playing') useGameStore.getState().setZone(zoneAt(playerRuntime));
  });
  return null;
}

/** Debug builds: expose the renderer (draw calls / triangles) to window.__VW__. */
function DebugRendererHook() {
  const gl = useThree((s) => s.gl);
  const scene = useThree((s) => s.scene);
  useEffect(() => {
    const bridge = (window as unknown as { __VW__?: { renderer?: unknown; scene?: unknown } }).__VW__;
    if (bridge) {
      bridge.renderer = gl;
      bridge.scene = scene;
    }
  }, [gl, scene]);
  return null;
}

/**
 * Mouse look: a press anywhere on the game (the 3D view or a HUD panel, not on a control) captures the
 * mouse so the camera turns without limits (Esc releases it); dragging turns it meanwhile.
 */
function CanvasInput() {
  const gl = useThree((s) => s.gl);
  useEffect(() => {
    const el = gl.domElement;
    input.setLookRequest(() => {
      const s = useGameStore.getState();
      if (s.phase === 'playing' && !s.pdaOpen && !s.statusOpen && !s.minigame) lockPointer(el);
    });
    return () => input.setLookRequest(null);
  }, [gl]);
  return null;
}

export function GameCanvas() {
  return (
    <Canvas
      shadows="percentage"
      dpr={config.lowQuality ? 1 : [1, 1.75]}
      camera={{ fov: 60, near: 0.1, far: 280, position: [playerRuntime.x, 4, playerRuntime.z + 7] }}
      gl={{ antialias: true, powerPreference: 'high-performance' }}
      onCreated={({ gl }) => {
        // Neutral tone mapping keeps the saturated cartoon palette (ACES greys bright colors out).
        gl.toneMapping = THREE.NeutralToneMapping;
        gl.toneMappingExposure = 1.0;
      }}
    >
      <color attach="background" args={[SKY_COLOR]} />
      <fog attach="fog" args={[SKY_COLOR, 90, 190]} />
      <Lighting />
      <StaticMerge>
        <Building />
        <Signs />
      </StaticMerge>
      <Ceiling />
      <WarehouseZones />
      <Suspense fallback={null}>
        <Physics gravity={[0, -24, 0]} timeStep="vary">
          <WorldColliders />
          <Player />
          <NpcLayer />
          <ThirdPersonCamera />
        </Physics>
      </Suspense>
      <InteractionSystem />
      <BalanceSystem />
      <WorkMarker />
      <ZoneTracker />
      <CanvasInput />
      {config.debug && <DebugRendererHook />}
    </Canvas>
  );
}
