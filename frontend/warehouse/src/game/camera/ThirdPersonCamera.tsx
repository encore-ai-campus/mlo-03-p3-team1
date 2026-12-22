import { useFrame, useThree } from '@react-three/fiber';
import { useRapier } from '@react-three/rapier';
import { useRef } from 'react';
import * as THREE from 'three';
import { input } from '../core/input';
import { CAMERA_RAY_GROUPS } from '../core/physics';
import { cameraRuntime, playerRuntime } from '../core/runtime';

const PIVOT_HEIGHT = 1.6;
const MIN_DISTANCE = 2.5;
const MAX_DISTANCE = 14;
const MIN_PITCH = -0.25;
const MAX_PITCH = 1.3;
const LOOK_SENSITIVITY = 0.0028;
const CLEARANCE = 0.3;
const AUTO_FOLLOW_DELAY = 2.5;

/**
 * PRD §2.3 third-person camera: orbits the player with the mouse (pointer lock or drag), zooms with the
 * wheel, pulls in when walls/racks would hide the player (Rapier ray against static colliders only) and
 * slowly swings behind the player when walking forward without mouse input.
 */
export function ThirdPersonCamera() {
  const camera = useThree((s) => s.camera);
  const { world, rapier } = useRapier();
  const pivot = useRef(new THREE.Vector3(playerRuntime.x, PIVOT_HEIGHT, playerRuntime.z));
  const current = useRef(cameraRuntime.distance);
  const target = useRef(cameraRuntime.distance);
  const ray = useRef(new rapier.Ray({ x: 0, y: 0, z: 0 }, { x: 0, y: 0, z: 1 }));

  useFrame((_, rawDt) => {
    const dt = Math.min(rawDt, 0.1);
    const look = input.consumeLook();
    const wheel = input.consumeWheel();
    if (look.dx !== 0 || look.dy !== 0) {
      cameraRuntime.yaw -= look.dx * LOOK_SENSITIVITY;
      cameraRuntime.pitch = THREE.MathUtils.clamp(cameraRuntime.pitch + look.dy * LOOK_SENSITIVITY, MIN_PITCH, MAX_PITCH);
      cameraRuntime.idleLook = 0;
    } else {
      cameraRuntime.idleLook += dt;
    }
    // cameraRuntime.distance may also be set from outside (debug bridge, cutscenes): adopt it.
    if (cameraRuntime.distance !== target.current) target.current = THREE.MathUtils.clamp(cameraRuntime.distance, MIN_DISTANCE, MAX_DISTANCE);
    if (wheel !== 0) target.current = THREE.MathUtils.clamp(target.current + wheel * 0.9, MIN_DISTANCE, MAX_DISTANCE);
    cameraRuntime.distance = target.current;

    // Auto-follow: drift behind the player while walking roughly away from the camera.
    if (cameraRuntime.idleLook > AUTO_FOLLOW_DELAY && playerRuntime.driver.speed > 1) {
      const behind = playerRuntime.heading + Math.PI;
      let diff = behind - cameraRuntime.yaw;
      diff = Math.atan2(Math.sin(diff), Math.cos(diff));
      if (Math.abs(diff) < 1.75) cameraRuntime.yaw += diff * Math.min(1, dt * 0.9);
    }

    const p = pivot.current;
    const follow = 1 - Math.exp(-dt * 18);
    p.x += (playerRuntime.x - p.x) * follow;
    p.y += (playerRuntime.y + PIVOT_HEIGHT - p.y) * follow;
    p.z += (playerRuntime.z - p.z) * follow;

    const { yaw, pitch } = cameraRuntime;
    const dir = { x: Math.sin(yaw) * Math.cos(pitch), y: Math.sin(pitch), z: Math.cos(yaw) * Math.cos(pitch) };
    let wanted = target.current;
    const r = ray.current;
    r.origin = { x: p.x, y: p.y, z: p.z };
    r.dir = dir;
    const hit = world.castRay(r, wanted + CLEARANCE, true, undefined, CAMERA_RAY_GROUPS);
    if (hit) wanted = Math.max(0.6, hit.timeOfImpact - CLEARANCE);

    // Snap in fast (never show the inside of a wall), ease back out slowly.
    const rate = wanted < current.current ? 30 : 4;
    current.current += (wanted - current.current) * Math.min(1, dt * rate);
    const d = current.current;
    camera.position.set(p.x + dir.x * d, p.y + dir.y * d, p.z + dir.z * d);
    camera.lookAt(p.x, p.y, p.z);
  }, -1);

  return null;
}
