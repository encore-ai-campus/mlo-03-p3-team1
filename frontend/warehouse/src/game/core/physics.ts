import { interactionGroups } from '@react-three/rapier';

/** Collision groups (PRD §5.2: the world, players and NPCs are separate bodies). */
export const GROUP_WORLD = 0;
export const GROUP_PLAYER = 1;
export const GROUP_NPC = 2;
const GROUP_CAMERA = 3;

export const WORLD_GROUPS = interactionGroups(GROUP_WORLD);
export const PLAYER_GROUPS = interactionGroups(GROUP_PLAYER);
export const NPC_GROUPS = interactionGroups(GROUP_NPC);
/** Camera occlusion rays only hit static geometry, never characters. */
export const CAMERA_RAY_GROUPS = interactionGroups(GROUP_CAMERA, [GROUP_WORLD]);

export const PLAYER_CAPSULE = { halfHeight: 0.5, radius: 0.35 };
export const NPC_CAPSULE = { halfHeight: 0.55, radius: 0.3 };
/** Distance from the feet to the capsule center. */
export const PLAYER_CENTER_Y = PLAYER_CAPSULE.halfHeight + PLAYER_CAPSULE.radius;
export const NPC_CENTER_Y = NPC_CAPSULE.halfHeight + NPC_CAPSULE.radius;
