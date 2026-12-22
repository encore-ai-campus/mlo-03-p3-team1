import { useFrame } from '@react-three/fiber';
import { CapsuleCollider, RigidBody, useRapier, type RapierCollider, type RapierRigidBody } from '@react-three/rapier';
import { useEffect, useRef } from 'react';
import type * as THREE from 'three';
import { locomotionAnim } from '../character/animation';
import { CharacterModel, type CharacterLook } from '../character/CharacterModel';
import { input } from '../core/input';
import { C } from '../kit/palette';
import { PLAYER_CAPSULE, PLAYER_CENTER_Y, PLAYER_GROUPS } from '../core/physics';
import { cameraRuntime, playerRuntime } from '../core/runtime';
import { headingTo } from '../world/geometry';
import { PLAYER_SPAWN } from '../world/layout';

export const WALK_SPEED = 4.2;
export const RUN_SPEED = 7.4;
const GRAVITY = 24;
const JUMP_VELOCITY = 7.2;
const ACCEL = 14;
/** Speed factor while carrying a box/tote/parcel, and while pushing a pick cart. */
const CARRY_FACTOR = 0.82;
const CART_FACTOR = 0.72;

type CharacterController = ReturnType<ReturnType<typeof useRapier>['world']['createCharacterController']>;

/** The player stands out from the NPC crew: orange hi-vis vest and a white (new hire) hard hat. */
const PLAYER_LOOK: CharacterLook = {
  variant: 'workerA',
  swaps: [
    [C.vest, 0xff8a1f],
    [C.yellow, C.white],
  ],
};

/**
 * Third-person player: kinematic capsule moved by Rapier's character controller (walls, racks and NPC
 * capsules block it; small steps are climbed). Movement is camera-relative. The visual model is a
 * sibling of the rigid body and follows the controller's result in the same frame (no camera lag).
 */
export function Player() {
  const { world } = useRapier();
  const body = useRef<RapierRigidBody>(null);
  const collider = useRef<RapierCollider>(null);
  const model = useRef<THREE.Group>(null);
  const motion = useRef({ vx: 0, vz: 0, vy: 0 });

  // Created and freed by the same effect (a WASM object must not outlive StrictMode's remount).
  const controllerRef = useRef<CharacterController | null>(null);
  useEffect(() => {
    const c = world.createCharacterController(0.02);
    c.setUp({ x: 0, y: 1, z: 0 });
    c.enableAutostep(0.35, 0.2, false);
    c.enableSnapToGround(0.3);
    c.setSlideEnabled(true);
    c.setMaxSlopeClimbAngle((50 * Math.PI) / 180);
    controllerRef.current = c;
    return () => {
      controllerRef.current = null;
      world.removeCharacterController(c);
    };
  }, [world]);

  useFrame((_, rawDt) => {
    const rb = body.current;
    const col = collider.current;
    const controller = controllerRef.current;
    if (!rb || !col || !controller) return;
    const dt = Math.min(rawDt, 1 / 20);
    const m = motion.current;

    if (playerRuntime.teleport) {
      const { x, z } = playerRuntime.teleport;
      rb.setTranslation({ x, y: PLAYER_CENTER_Y + 0.05, z }, true);
      playerRuntime.x = x;
      playerRuntime.z = z;
      playerRuntime.teleport = null;
      m.vx = m.vz = m.vy = 0;
      return;
    }

    // Camera-relative intent (none while a work action is in progress).
    const action = playerRuntime.action;
    const axes = action ? { x: 0, y: 0 } : input.moveAxes();
    const yaw = cameraRuntime.yaw;
    const fx = -Math.sin(yaw);
    const fz = -Math.cos(yaw);
    const rx = Math.cos(yaw);
    const rz = -Math.sin(yaw);
    let ix = fx * axes.y + rx * axes.x;
    let iz = fz * axes.y + rz * axes.x;
    const len = Math.hypot(ix, iz);
    if (len > 0) {
      ix /= len;
      iz /= len;
    }
    const running = input.running && len > 0;
    const carry = playerRuntime.driver.carry;
    const speed = (running ? RUN_SPEED : WALK_SPEED) * (carry === 'cart' ? CART_FACTOR : carry ? CARRY_FACTOR : 1);
    const k = Math.min(1, dt * ACCEL);
    m.vx += (ix * speed - m.vx) * k;
    m.vz += (iz * speed - m.vz) * k;

    const grounded = playerRuntime.grounded;
    if (grounded && m.vy <= 0) m.vy = -1;
    if (grounded && input.jumping && !action && carry !== 'cart') m.vy = JUMP_VELOCITY;
    m.vy -= GRAVITY * dt;

    controller.computeColliderMovement(col, { x: m.vx * dt, y: m.vy * dt, z: m.vz * dt });
    const move = controller.computedMovement();
    const pos = rb.translation();
    const next = { x: pos.x + move.x, y: pos.y + move.y, z: pos.z + move.z };
    if (m.vy > 0 && move.y < m.vy * dt * 0.5) m.vy = 0; // bumped the head
    playerRuntime.grounded = controller.computedGrounded();

    if (next.y < -5) {
      playerRuntime.teleport = { x: PLAYER_SPAWN.x, z: PLAYER_SPAWN.z };
      return;
    }
    rb.setNextKinematicTranslation(next);

    const horizontal = Math.hypot(move.x, move.z) / dt;
    const turnTo = action?.face ? headingTo(next, action.face) : len > 0 && horizontal > 0.2 ? Math.atan2(m.vx, m.vz) : null;
    if (turnTo !== null) {
      let diff = turnTo - playerRuntime.heading;
      diff = Math.atan2(Math.sin(diff), Math.cos(diff));
      playerRuntime.heading += diff * Math.min(1, dt * 12);
    }
    playerRuntime.x = next.x;
    playerRuntime.y = next.y - PLAYER_CENTER_Y;
    playerRuntime.z = next.z;
    const driver = playerRuntime.driver;
    driver.speed = horizontal;
    if (action) driver.anim = action.anim;
    else if (!playerRuntime.grounded && m.vy > 0.5 && !carry) driver.anim = 'jump';
    else driver.anim = locomotionAnim(carry, horizontal > 0.3, running);

    if (model.current) {
      model.current.position.set(next.x, next.y - PLAYER_CENTER_Y, next.z);
      model.current.rotation.y = playerRuntime.heading;
    }
  }, -2);

  return (
    <>
      <RigidBody
        ref={body}
        type="kinematicPosition"
        colliders={false}
        position={[PLAYER_SPAWN.x, PLAYER_CENTER_Y + 0.05, PLAYER_SPAWN.z]}
        enabledRotations={[false, false, false]}
        collisionGroups={PLAYER_GROUPS}
      >
        <CapsuleCollider ref={collider} args={[PLAYER_CAPSULE.halfHeight, PLAYER_CAPSULE.radius]} collisionGroups={PLAYER_GROUPS} />
      </RigidBody>
      <group ref={model} position={[PLAYER_SPAWN.x, 0, PLAYER_SPAWN.z]} rotation={[0, PLAYER_SPAWN.rotationY, 0]}>
        <CharacterModel look={PLAYER_LOOK} driver={playerRuntime.driver} />
      </group>
    </>
  );
}
