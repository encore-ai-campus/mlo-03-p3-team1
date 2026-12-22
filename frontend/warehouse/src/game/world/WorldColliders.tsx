import { CuboidCollider, RigidBody } from '@react-three/rapier';
import { WORLD_GROUPS } from '../core/physics';
import { OBSTACLES, OVERHEAD_COLLIDERS } from './layout';
import { BOUNDS, WAREHOUSE } from './layoutData';

/** Static colliders generated from the same obstacle list the navigation grid uses. */
export function WorldColliders() {
  const w = BOUNDS.maxX - BOUNDS.minX;
  const d = BOUNDS.maxZ - BOUNDS.minZ;
  return (
    <RigidBody type="fixed" colliders={false}>
      {/* floor (extends outside so the camera ray always finds ground) */}
      <CuboidCollider args={[150, 0.5, 150]} position={[0, -0.5, 0]} collisionGroups={WORLD_GROUPS} />
      {/* ceiling */}
      <CuboidCollider args={[w / 2 + 1, 0.25, d / 2 + 1]} position={[0, WAREHOUSE.height + 0.25, 0]} collisionGroups={WORLD_GROUPS} />
      {[...OBSTACLES, ...OVERHEAD_COLLIDERS].map((o) => (
        <CuboidCollider key={o.id} args={[o.box.w / 2, o.box.h / 2, o.box.d / 2]} position={[o.box.x, o.box.y, o.box.z]} collisionGroups={WORLD_GROUPS} />
      ))}
    </RigidBody>
  );
}
