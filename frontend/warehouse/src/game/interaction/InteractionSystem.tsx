import { Html } from '@react-three/drei';
import { useFrame } from '@react-three/fiber';
import { useEffect, useRef, useState } from 'react';
import { JOB_META } from '../../domain/types';
import { localWms } from '../../mock/localWms';
import { useGameStore, type InteractionTarget } from '../../state/gameStore';
import { config } from '../../config';
import { input, releasePointer } from '../core/input';
import { playClock } from '../core/playClock';
import { playerRuntime, type PlayerAction } from '../core/runtime';
import { miniGames } from '../minigames/controller';
import { distanceToRect } from '../world/geometry';
import { INTERACTABLES } from '../world/layout';
import { getGameServices, hasGameServices } from '../services';
import { isPromise, andThen } from '../../wms/maybe';
import type { MiniGameSpec } from '../minigames/types';
import { PLAYER_JOB_LABEL, type WorkResult } from '../work/PlayerWork';

const NPC_RANGE = 2.4;

/**
 * PRD §4.2 interaction system: finds the best object within reach (distance + facing), shows the
 * "[E] …" prompt above it and handles the E key. Work interactions (taking a carton, confirming a
 * putaway…) go through PlayerWork, which reports WmsCommands; the WMS owns the business state (PRD §11).
 */
export function InteractionSystem() {
  const target = useGameStore((s) => s.target);
  const panelOpen = useGameStore((s) => s.pdaOpen || s.statusOpen);
  const acting = useGameStore((s) => s.action !== null);
  /** The NPC in reach is talking: its speech bubble takes the place of the prompt. */
  const [speaking, setSpeaking] = useState(false);
  const acc = useRef(0);

  // Timed work action: runs every frame, applies the work when it ends. In API mode the WMS answers
  // asynchronously: the player stays in place ("서버 확인 중") until the server confirmed or refused.
  useFrame((_, dt) => {
    const action = playerRuntime.action;
    if (!action || action.waiting || action.held || playClock.paused) return;
    action.elapsed += Math.min(dt, 0.1);
    if (action.elapsed < action.duration) return;
    const done = () => {
      if (playerRuntime.action === action) playerRuntime.action = null;
      useGameStore.getState().setAction(null);
    };
    const finished = action.finish();
    if (!isPromise(finished)) {
      done();
      return;
    }
    action.waiting = true;
    useGameStore.getState().setAction({ label: 'WMS 서버 확인 중…', duration: action.duration });
    finished
      .catch((err: unknown) => {
        console.error('[work] action failed', err);
        useGameStore.getState().toast('작업 처리 중 오류가 발생했어요. 다시 시도하세요.', 'warn');
      })
      .finally(done);
  });

  useFrame((_, dt) => {
    acc.current += dt;
    if (acc.current < 0.1) return;
    acc.current = 0;
    const store = useGameStore.getState();
    if (store.phase !== 'playing') return;
    const p = { x: playerRuntime.x, z: playerRuntime.z };
    const fx = Math.sin(playerRuntime.heading);
    const fz = Math.cos(playerRuntime.heading);
    let best: InteractionTarget | null = null;
    let bestScore = Infinity;

    for (const def of INTERACTABLES) {
      const d = distanceToRect(p, def.rect);
      if (d > def.range) continue;
      const cx = (def.rect.minX + def.rect.maxX) / 2 - p.x;
      const cz = (def.rect.minZ + def.rect.maxZ) / 2 - p.z;
      const facing = (cx * fx + cz * fz) / (Math.hypot(cx, cz) || 1);
      const score = d - facing * 0.8;
      if (score < bestScore) {
        bestScore = score;
        best = { id: def.id, kind: def.kind, label: def.label, anchor: def.anchor, locations: def.locations, entityId: def.ref.entityId, rect: def.rect };
      }
    }
    for (const brain of getGameServices().npcManager.brains) {
      const d = Math.hypot(brain.pos.x - p.x, brain.pos.z - p.z);
      if (d > NPC_RANGE) continue;
      const facing = ((brain.pos.x - p.x) * fx + (brain.pos.z - p.z) * fz) / (d || 1);
      const score = d - facing * 0.8 - 0.6;
      if (score < bestScore) {
        bestScore = score;
        best = {
          id: `npc-${brain.profile.code}`,
          kind: 'NPC',
          label: `${brain.profile.name}(${JOB_META[brain.profile.job].name})에게 말 걸기`,
          anchor: { x: brain.pos.x, y: 2.75, z: brain.pos.z },
          npcCode: brain.profile.code,
        };
      }
    }
    if (best && best.kind !== 'NPC' && hasGameServices()) {
      const prompt = getGameServices().playerWork.prompt(best);
      if (prompt) best = { ...best, label: prompt };
    }
    store.setTarget(best);
    const npcCode = best?.npcCode;
    setSpeaking(!!npcCode && !!getGameServices().npcManager.byCode(npcCode)?.speech);
  });

  useEffect(() => input.onAction((action) => action === 'interact' && interact()), []);

  // Keep the player's hands and the HUD in step with the work state (actions, PDA cancel).
  useEffect(() => {
    if (!hasGameServices()) return;
    const work = getGameServices().playerWork;
    const sync = () => {
      playerRuntime.driver.carry = work.carry;
      useGameStore.getState().setWork(work.view(), work.completed);
    };
    sync();
    return work.subscribe(sync);
  }, []);

  if (!target || panelOpen || acting || speaking) return null;
  return (
    <Html position={[target.anchor.x, target.anchor.y, target.anchor.z]} center zIndexRange={[5, 3]} style={{ pointerEvents: 'none' }}>
      <div className="interact-prompt">
        <kbd>E</kbd>
        <span>{target.label}</span>
      </div>
    </Html>
  );
}

/** Shows the outcome of a finished work action (hands and HUD are synced by the work subscription). */
function applyResult(result: WorkResult): void {
  const store = useGameStore.getState();
  store.toast(result.message, result.tone);
  store.log(result.message);
  if (result.completed) {
    store.gainXp(result.xp ?? 0);
    store.toast(`${PLAYER_JOB_LABEL[result.completed]} 완료 (+${result.xp ?? 0} XP)`, 'success');
    store.completeTask(`job-${result.completed}`);
  }
}

/**
 * The step's mini-game replaces its timer: the player keeps animating at the station until it is
 * played, then the step is applied (whatever the grade: the grade only scores). Esc stops the step.
 */
function playMiniGame(action: PlayerAction, spec: MiniGameSpec): void {
  action.held = true;
  releasePointer();
  void miniGames.open(spec).then((result) => {
    if (playerRuntime.action !== action) return;
    if (!result) {
      playerRuntime.action = null;
      useGameStore.getState().setAction(null);
      getGameServices().score.settle();
      useGameStore.getState().toast('작업을 멈췄어요. 다시 E를 누르면 이어서 할 수 있어요.', 'info');
      return;
    }
    getGameServices().score.addGame(result);
    action.held = false;
    action.elapsed = action.duration;
  });
}

function interact(): void {
  const store = useGameStore.getState();
  const target = store.target;
  if (!target || store.phase !== 'playing' || playerRuntime.action) return;
  const wms = localWms.getState();

  if (target.kind !== 'NPC') {
    const outcome = getGameServices().playerWork.interact(target);
    if (outcome.kind === 'message') {
      store.toast(outcome.message, outcome.tone);
      return;
    }
    if (outcome.kind === 'action') {
      const face = target.rect ? { x: (target.rect.minX + target.rect.maxX) / 2, z: (target.rect.minZ + target.rect.maxZ) / 2 } : { x: target.anchor.x, z: target.anchor.z };
      const { score } = getGameServices();
      const action: PlayerAction = {
        label: outcome.label,
        anim: outcome.anim,
        duration: outcome.duration,
        elapsed: 0,
        face,
        finish: () =>
          andThen(outcome.finish(), (result) => {
            applyResult(result);
            score.settle();
          }),
      };
      playerRuntime.action = action;
      store.setAction({ label: outcome.label, duration: outcome.duration });
      if (outcome.minigame && config.minigames) playMiniGame(action, outcome.minigame);
      return;
    }
  }

  switch (target.kind) {
    case 'RACK_BAY':
    case 'PICK_BAY': {
      store.openPda('inventory', target.locations ?? null);
      store.log(`로케이션 조회: ${target.locations?.[0]?.slice(0, 3)} 랙 ${target.locations?.[0]?.slice(-2)}번 칸`);
      store.completeTask('rack');
      break;
    }
    case 'INBOUND_DOCK': {
      store.openPda('inbound');
      store.log(`입고 도크 ${target.entityId} 입고 예정 확인`);
      break;
    }
    case 'SHIPPING_DOCK': {
      const shipped = wms.shippedByDock[target.entityId ?? ''] ?? 0;
      const waiting = wms.shipQueue.filter((e) => e.dock === target.entityId && !e.taken).length;
      store.toast(`출고 도크 ${target.entityId}: 출고 완료 ${shipped}건 · 분류 라인 대기 ${waiting}건`);
      store.log(`출고 도크 ${target.entityId} 상태 확인`);
      break;
    }
    case 'PACKING_STATION': {
      const queue = wms.packQueue.filter((e) => !e.taken).length;
      store.toast(`포장 작업대 ${target.entityId}: PACK-IN 대기 토트 ${queue}개 · 오늘 포장 완료 ${wms.counters.packedOrders}건`);
      store.log(`포장 작업대 ${target.entityId} 확인`);
      break;
    }
    case 'WORK_TABLE': {
      store.toast(`${target.entityId} 작업대: 오늘 입고 검수 ${wms.counters.receivedCartons}박스 (${wms.counters.receivedUnits}개)`);
      store.log(`작업대 ${target.entityId} 확인`);
      break;
    }
    case 'OFFICE_MONITOR':
      store.setStatusOpen(true);
      store.log('사무실 작업 현황 모니터 확인');
      break;
    case 'TIME_CLOCK':
      if (store.checkIn()) {
        store.toast('출근 완료! 오늘의 작업(신입 교육)이 배정되었습니다. Tab: 작업 현황 · F: PDA', 'success');
        store.log('출근 체크 완료');
      } else {
        store.toast('이미 출근 체크를 했어요.');
      }
      break;
    case 'VENDING':
      store.toast('🥤 시원한 이온음료를 뽑았어요. 수분 보충 완료!');
      break;
    case 'FORKLIFT':
      store.toast('지게차는 자격을 갖춘 FORKLIFT 직무 NPC만 운전할 수 있어요. 직접 적치는 1–2층 로케이션까지 지시돼요.');
      break;
    case 'OUTBOUND_DOCK': {
      const shipped = wms.shippedByDock[target.entityId ?? ''] ?? 0;
      store.toast(`출고 도크 ${target.entityId}: 오늘 출고 ${shipped}건 · 분류 라인 끝에서 택배를 집어 오면 상차할 수 있어요.`);
      break;
    }
    case 'INBOUND_CONVEYOR':
    case 'PUTAWAY_STAGE':
    case 'PICK_CART':
    case 'PACK_IN':
      store.toast(target.label);
      break;
    case 'NPC': {
      const brain = target.npcCode ? getGameServices().npcManager.byCode(target.npcCode) : undefined;
      if (!brain) break;
      const line = brain.talk({ x: playerRuntime.x, z: playerRuntime.z });
      store.log(`${brain.profile.name}: “${line}”`);
      store.completeTask('talk');
      break;
    }
  }
}
