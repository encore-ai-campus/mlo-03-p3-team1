import { Html } from '@react-three/drei';
import { useFrame } from '@react-three/fiber';
import { CapsuleCollider, RigidBody, type RapierRigidBody } from '@react-three/rapier';
import { useEffect, useMemo, useRef, useState } from 'react';
import * as THREE from 'three';
import { JOB_META, type NpcJob } from '../../domain/types';
import { useGameStore } from '../../state/gameStore';
import { CharacterModel, type CharacterLook } from '../character/CharacterModel';
import { C } from '../kit/palette';
import type { PersonVariant } from '../kit/people';
import { NPC_CAPSULE, NPC_CENTER_Y, NPC_GROUPS } from '../core/physics';
import { playerRuntime } from '../core/runtime';
import { nameTagTexture } from '../core/textures';
import { getGameServices } from '../services';
import type { NpcBrain } from './NpcBrain';

const CREW: PersonVariant[] = ['workerA', 'workerB', 'merchA'];

/** Kit people: floor crew in hi-vis vests with a hard hat in their job color; the manager without one. */
function lookFor(job: NpcJob, index: number): CharacterLook {
  if (job === 'MANAGER') return { variant: 'merchB' };
  const helmet = new THREE.Color(JOB_META[job].vest).getHex();
  return { variant: CREW[index % CREW.length], swaps: job === 'FORKLIFT' ? [] : [[C.yellow, helmet]] };
}

/** Runs the NPC simulation each frame and pushes a throttled snapshot to the UI store. */
export function NpcLayer() {
  const { npcManager } = getGameServices();
  const setNpcs = useGameStore((s) => s.setNpcs);
  const acc = useRef(0);

  useFrame((_, dt) => {
    npcManager.update(dt, { x: playerRuntime.x, z: playerRuntime.z });
    acc.current += dt;
    if (acc.current > 0.25) {
      acc.current = 0;
      setNpcs(npcManager.snapshots());
    }
  }, -3);

  return (
    <>
      {npcManager.brains.map((brain, i) => (
        <Npc key={brain.profile.code} brain={brain} index={i} />
      ))}
    </>
  );
}

function Npc({ brain, index }: { brain: NpcBrain; index: number }) {
  const body = useRef<RapierRigidBody>(null);
  const model = useRef<THREE.Group>(null);
  const tag = useRef<THREE.Sprite>(null);
  const look = useMemo(() => lookFor(brain.profile.job, index), [brain.profile.job, index]);
  const tagTexture = useMemo(() => nameTagTexture(brain.profile.name, JOB_META[brain.profile.job].name, JOB_META[brain.profile.job].vest), [brain.profile]);
  const [speech, setSpeech] = useState<string | null>(null);
  const lastSpeech = useRef<string | null>(null);

  useEffect(() => () => tagTexture.dispose(), [tagTexture]);

  useFrame(() => {
    const { x, z } = brain.pos;
    body.current?.setNextKinematicTranslation({ x, y: NPC_CENTER_Y, z });
    if (model.current) {
      model.current.position.set(x, 0, z);
      model.current.rotation.y = brain.heading;
    }
    if (tag.current) {
      const d = Math.hypot(x - playerRuntime.x, z - playerRuntime.z);
      tag.current.visible = d < 28;
    }
    const text = brain.speech?.text ?? null;
    if (text !== lastSpeech.current) {
      lastSpeech.current = text;
      setSpeech(text);
    }
  });

  return (
    <>
      <RigidBody ref={body} type="kinematicPosition" colliders={false} position={[brain.pos.x, NPC_CENTER_Y, brain.pos.z]} collisionGroups={NPC_GROUPS}>
        <CapsuleCollider args={[NPC_CAPSULE.halfHeight, NPC_CAPSULE.radius]} collisionGroups={NPC_GROUPS} />
      </RigidBody>
      <group ref={model} position={[brain.pos.x, 0, brain.pos.z]}>
        <CharacterModel look={look} driver={brain.driver} />
        <sprite ref={tag} position={[0, 2.05, 0]} scale={[1.5, 0.375, 1]} renderOrder={10}>
          <spriteMaterial map={tagTexture} depthWrite={false} transparent />
        </sprite>
        {speech && (
          <Html position={[0, 2.95, 0]} center zIndexRange={[9, 6]} style={{ pointerEvents: 'none' }}>
            <div className="speech-bubble">{speech}</div>
          </Html>
        )}
      </group>
    </>
  );
}
