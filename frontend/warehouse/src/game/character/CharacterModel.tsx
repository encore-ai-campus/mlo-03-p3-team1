import { useFrame } from '@react-three/fiber';
import { useMemo, useRef } from 'react';
import * as THREE from 'three';
import { PICK_CART } from '../kit/custom';
import { kitObject } from '../kit/kitAssets';
import { castsShadow } from '../kit/palette';
import { BODY_BASE_Y, FOOT_REST, HAND_REST, personParts, type PersonPiece, type PersonVariant, type Recolor } from '../kit/people';
import type { AnimDriver, AnimName, CarryKind } from './animation';

/** Which kit person to use and how to recolor it (vest, hard hat). */
export interface CharacterLook {
  variant: PersonVariant;
  swaps?: Recolor;
}

type V3 = [number, number, number];

/** Pose of a kit person: body bob / lean / turn, and where the free-floating hands and feet are. */
interface Pose {
  bodyY: number;
  lean: number;
  twist: number;
  hands: [V3, V3];
  handTilt: number;
  feet: [V3, V3];
}

const rest = (v: THREE.Vector3): V3 => [v.x, v.y, v.z];

/**
 * Procedural pose for a clip at time t (the kit's own idle / walk / carry poses, animated, plus the
 * work clips). `phase` advances with distance walked so feet don't slide. The model faces +z.
 */
function targetPose(anim: AnimName, moving: boolean, t: number, phase: number): Pose {
  const p: Pose = {
    bodyY: 0,
    lean: 0,
    twist: 0,
    hands: [rest(HAND_REST[0]), rest(HAND_REST[1])],
    handTilt: 0,
    feet: [rest(FOOT_REST[0]), rest(FOOT_REST[1])],
  };
  const step = (amp: number) => {
    const s = Math.sin(phase);
    const c = Math.cos(phase);
    p.feet[0] = [-0.15, Math.max(0, c) * amp * 0.35, 0.06 + s * amp];
    p.feet[1] = [0.15, Math.max(0, -c) * amp * 0.35, 0.06 - s * amp];
    p.bodyY = Math.abs(c) * amp * 0.12;
    p.twist = s * amp * 0.25;
    return s;
  };
  const breathe = () => {
    p.bodyY = Math.sin(t * 2.1) * 0.006;
    p.hands[0][1] += Math.sin(t * 1.3) * 0.01;
    p.hands[1][1] += Math.sin(t * 1.3 + 1) * 0.01;
  };
  const front = (y: number, z: number, spread = 0.24): [V3, V3] => [
    [-spread, y, z],
    [spread, y, z],
  ];

  switch (anim) {
    case 'walk':
    case 'run': {
      const run = anim === 'run';
      const amp = run ? 0.3 : 0.24;
      const s = step(amp);
      p.hands[0] = [-0.42, 0.44, 0.06 - s * amp * 1.1];
      p.hands[1] = [0.42, 0.44, 0.06 + s * amp * 1.1];
      p.lean = run ? 0.12 : 0.03;
      break;
    }
    case 'carry':
      if (moving) step(0.2);
      else breathe();
      p.hands = front(0.62, 0.5);
      p.handTilt = -1.2;
      break;
    case 'pushCart':
      if (moving) step(0.2);
      else breathe();
      p.hands = front(0.9, 0.42, 0.27);
      p.handTilt = -1.0;
      p.lean = 0.08;
      break;
    case 'pick': {
      const k = 0.5 + 0.5 * Math.sin(t * 4.2);
      p.hands = [
        [-0.26, 0.75 + 0.35 * k, 0.42],
        [0.26, 0.75 + 0.35 * (1 - k), 0.42],
      ];
      p.handTilt = -1.0;
      p.lean = 0.08 + 0.06 * k;
      break;
    }
    case 'scan':
      breathe();
      p.hands[1] = [0.22, 0.86 + Math.sin(t * 6) * 0.01, 0.42];
      p.handTilt = -0.9;
      break;
    case 'inspect':
      breathe();
      p.lean = 0.2;
      p.hands = [
        [-0.25, 0.62 + Math.sin(t * 3) * 0.05, 0.48],
        [0.25, 0.62 - Math.sin(t * 3) * 0.05, 0.48],
      ];
      p.handTilt = -0.8;
      break;
    case 'pack':
      breathe();
      p.lean = 0.14;
      p.hands = [
        [-0.24 + Math.sin(t * 7) * 0.05, 0.76, 0.45],
        [0.24 + Math.cos(t * 7) * 0.05, 0.76, 0.45],
      ];
      p.handTilt = -1.1;
      break;
    case 'sit':
      p.bodyY = 0.17;
      p.feet = [
        [-0.16, 0, 0.42],
        [0.16, 0, 0.42],
      ];
      p.hands = front(0.6, 0.32, 0.3);
      p.lean = -0.06 + Math.sin(t * 0.7) * 0.02;
      break;
    case 'wave':
      breathe();
      p.hands[1] = [0.5, 1.35 + Math.sin(t * 9) * 0.04, 0.12 + Math.sin(t * 9) * 0.08];
      break;
    case 'jump':
      p.feet = [
        [-0.17, 0.16, 0.02],
        [0.17, 0.08, 0.2],
      ];
      p.hands = [
        [-0.5, 0.72, 0.1],
        [0.5, 0.72, 0.1],
      ];
      break;
    case 'idle':
    default:
      if (moving) {
        const s = step(0.2);
        p.hands[0][2] = 0.06 - s * 0.2;
        p.hands[1][2] = 0.06 + s * 0.2;
      } else breathe();
  }
  return p;
}

function lerp3(a: V3, b: V3, k: number): void {
  a[0] += (b[0] - a[0]) * k;
  a[1] += (b[1] - a[1]) * k;
  a[2] += (b[2] - a[2]) * k;
}

function meshesOf(pieces: PersonPiece[]): THREE.Group {
  const g = new THREE.Group();
  for (const piece of pieces) {
    const mesh = new THREE.Mesh(piece.geometry, piece.material);
    mesh.castShadow = castsShadow(piece.kind);
    mesh.receiveShadow = true;
    g.add(mesh);
  }
  return g;
}

const MAX_STACK = 4;

type CarryItems = Record<Exclude<CarryKind, null>, THREE.Object3D> & { scanner: THREE.Object3D };

/** Things a person carries: kit cartons, the kit's green bin as a tote, and the custom cart / scanner. */
function carryItems(): CarryItems {
  const place = (o: THREE.Object3D, pos: V3, scale = 1) => {
    o.position.set(...pos);
    o.scale.setScalar(scale);
    o.visible = false;
    return o;
  };
  const cart = new THREE.Group();
  cart.add(kitObject('pickCart'));
  const tote = kitObject('binGreen');
  tote.position.set(0, PICK_CART.decks[1] + 0.015, 0.05);
  tote.rotation.y = Math.PI / 2;
  tote.scale.setScalar(0.45);
  cart.add(tote);
  // Parcels stack in the arms (shipping: up to MAX_STACK); each one sits on the previous one.
  const parcel = new THREE.Group();
  const one = kitObject('cartonWhite');
  const height = new THREE.Box3().setFromObject(one).getSize(new THREE.Vector3()).y || 0.3;
  for (let i = 0; i < MAX_STACK; i += 1) {
    const box = i === 0 ? one : kitObject('cartonWhite');
    box.position.set(i % 2 ? 0.03 : -0.02, i * height * 0.98, i % 2 ? -0.02 : 0.01);
    box.rotation.y = i % 2 ? 0.12 : -0.05;
    parcel.add(box);
  }
  return {
    box: place(kitObject('carton'), [0, 0.6, 0.58], 0.9),
    tote: place(kitObject('binGreen'), [0, 0.6, 0.52], 0.42),
    parcel: place(parcel, [0, 0.62, 0.52], 0.8),
    cart: place(cart, [0, 0, 0.72]),
    scanner: place(kitObject('scanner'), [0, 0.04, 0.06]),
  };
}

/**
 * A kit person (참고/glb/people), animated procedurally: the pill-shaped body bobs, leans and turns,
 * and the detached hands and feet move freely (the kit's idle / walk / carry poses, animated).
 */
export function CharacterModel({ look, driver }: { look: CharacterLook; driver: AnimDriver }) {
  const parts = useMemo(() => personParts(look.variant, look.swaps), [look]);
  const rig = useMemo(() => {
    const body = meshesOf(parts.body);
    const hands = parts.hands.map((h) => meshesOf([h]));
    const feet = parts.feet.map((f) => meshesOf([f]));
    const items = carryItems();
    hands[1].add(items.scanner);
    const root = new THREE.Group();
    root.add(body, ...hands, ...feet, items.box, items.tote, items.parcel, items.cart);
    return { root, body, hands, feet, items };
  }, [parts]);
  const state = useRef({ t: Math.random() * 10, phase: 0, tilt: 0, pose: null as Pose | null });

  useFrame((_, rawDt) => {
    const dt = Math.min(rawDt, 0.1);
    const s = state.current;
    s.t += dt;
    const moving = driver.speed > 0.15;
    s.phase += Math.min(driver.speed * 5.2, 15) * dt;
    const target = targetPose(driver.anim, moving, s.t, s.phase);
    if (!s.pose) s.pose = structuredClone(target);
    const p = s.pose;
    const k = Math.min(1, dt * 14);
    p.bodyY += (target.bodyY - p.bodyY) * k;
    p.lean += (target.lean - p.lean) * k;
    p.twist += (target.twist - p.twist) * k;
    p.handTilt += (target.handTilt - p.handTilt) * k;
    for (let i = 0; i < 2; i += 1) {
      lerp3(p.hands[i], target.hands[i], k);
      lerp3(p.feet[i], target.feet[i], k);
    }

    rig.body.position.set(0, BODY_BASE_Y + p.bodyY, 0);
    rig.body.rotation.set(p.lean, p.twist, 0);
    rig.hands.forEach((h, i) => {
      h.position.set(p.hands[i][0], p.hands[i][1] + p.bodyY, p.hands[i][2]);
      h.rotation.set(p.handTilt, 0, 0);
    });
    rig.feet.forEach((f, i) => f.position.set(...p.feet[i]));

    const carry = driver.carry;
    rig.items.box.visible = carry === 'box';
    rig.items.tote.visible = carry === 'tote';
    rig.items.parcel.visible = carry === 'parcel';
    rig.items.cart.visible = carry === 'cart';
    rig.items.scanner.visible = driver.anim === 'scan' && !carry;
    rig.items.box.position.y = 0.6 + p.bodyY;
    rig.items.tote.position.y = 0.6 + p.bodyY;
    rig.items.parcel.position.y = 0.62 + p.bodyY;
    const stack = Math.max(1, Math.min(MAX_STACK, driver.stack));
    rig.items.parcel.children.forEach((c, i) => (c.visible = i < stack));
    // A load out of balance leans sideways (around the forward axis), the body leans against it.
    s.tilt += (driver.tilt - s.tilt) * k;
    const roll = -s.tilt * 0.55;
    rig.items.box.rotation.z = roll;
    rig.items.tote.rotation.z = roll;
    rig.items.parcel.rotation.z = roll;
    rig.items.box.position.x = s.tilt * 0.12;
    rig.items.parcel.position.x = s.tilt * 0.12;
    rig.body.rotation.z = s.tilt * 0.12;
  });

  return <primitive object={rig.root} />;
}
