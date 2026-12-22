import { useThree } from '@react-three/fiber';
import { useEffect } from 'react';
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { config } from '../../config';

/**
 * The lighting of the low-poly kit's own viewer (참고/src/main.js), so the kit models keep their
 * colours: a soft room environment for the bright, clean fill, a cool sky / grey ground hemisphere
 * light and one warm sun from the south-west for crisp low-poly shadows.
 */
export const SKY_COLOR = '#1d4d8c';
const SUN_DIRECTION = new THREE.Vector3(-0.55, 1.25, 0.6).normalize();
const SUN_DISTANCE = 80;
const SHADOW_HALF = 42; // covers the 60 × 55 m hall seen along the sun direction

export function Lighting() {
  const gl = useThree((s) => s.gl);
  const scene = useThree((s) => s.scene);
  useEffect(() => {
    const pmrem = new THREE.PMREMGenerator(gl);
    const room = new RoomEnvironment();
    const env = pmrem.fromScene(room, 0.04).texture;
    room.dispose();
    pmrem.dispose();
    scene.environment = env;
    scene.environmentIntensity = 0.45;
    return () => {
      if (scene.environment === env) scene.environment = null;
      env.dispose();
    };
  }, [gl, scene]);

  const mapSize = config.lowQuality ? 2048 : 4096;
  const sun = SUN_DIRECTION.clone().multiplyScalar(SUN_DISTANCE);
  return (
    <>
      <hemisphereLight args={['#e4efff', '#8b8f9a', 1.0]} />
      <directionalLight
        position={[sun.x, sun.y, sun.z]}
        intensity={2.15}
        color="#fff2dc"
        castShadow
        shadow-mapSize={[mapSize, mapSize]}
        shadow-bias={-0.0004}
        shadow-normalBias={0.03}
        shadow-camera-left={-SHADOW_HALF}
        shadow-camera-right={SHADOW_HALF}
        shadow-camera-top={SHADOW_HALF}
        shadow-camera-bottom={-SHADOW_HALF}
        shadow-camera-near={1}
        shadow-camera-far={SUN_DISTANCE * 2}
      />
    </>
  );
}
