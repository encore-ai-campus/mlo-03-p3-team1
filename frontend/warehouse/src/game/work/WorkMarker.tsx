import { Html } from '@react-three/drei';
import { useFrame } from '@react-three/fiber';
import { useMemo, useRef } from 'react';
import * as THREE from 'three';
import { useGameStore } from '../../state/gameStore';

const ORANGE = '#ff8a1f';

/**
 * Guidance for the player's current work: a bobbing arrow over the next station and, for rack work,
 * a glowing outline around the exact location (slot) to scan.
 */
export function WorkMarker() {
  const target = useGameStore((s) => s.work?.target ?? null);
  const arrow = useRef<THREE.Group>(null);
  const edges = useMemo(() => new THREE.EdgesGeometry(new THREE.BoxGeometry(1, 1, 1)), []);
  const lineMat = useMemo(() => new THREE.LineBasicMaterial({ color: ORANGE, depthTest: false, transparent: true }), []);
  const arrowMat = useMemo(() => new THREE.MeshStandardMaterial({ color: ORANGE, emissive: '#ff7a00', emissiveIntensity: 0.9 }), []);
  const fillMat = useMemo(() => new THREE.MeshBasicMaterial({ color: ORANGE, transparent: true, opacity: 0.22, depthWrite: false }), []);

  useFrame(({ clock }) => {
    if (!arrow.current || !target) return;
    const t = clock.elapsedTime;
    arrow.current.position.y = target.y + Math.sin(t * 3) * 0.15;
    arrow.current.rotation.y = t * 1.5;
    lineMat.opacity = 0.65 + Math.sin(t * 5) * 0.3;
  });

  if (!target) return null;
  const h = target.highlight;
  return (
    <group>
      <group ref={arrow} position={[target.x, target.y, target.z]}>
        <mesh rotation={[Math.PI, 0, 0]} material={arrowMat} renderOrder={12}>
          <coneGeometry args={[0.32, 0.62, 4]} />
        </mesh>
      </group>
      <Html position={[target.x, target.y + 0.8, target.z]} center zIndexRange={[7, 1]} style={{ pointerEvents: 'none' }}>
        <div className="work-marker-label">{target.label}</div>
      </Html>
      {h && (
        <group position={[h.x, h.y, h.z]} scale={[h.w, h.h, h.d]}>
          <lineSegments geometry={edges} material={lineMat} renderOrder={11} />
          <mesh material={fillMat}>
            <boxGeometry args={[1, 1, 1]} />
          </mesh>
        </group>
      )}
    </group>
  );
}
