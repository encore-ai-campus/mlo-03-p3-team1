import { useEffect, useState } from 'react';
import { miniGames } from '../../game/minigames/controller';
import { GRADE_LABEL, MINIGAME_META, type MiniGameResult, type MiniGameSpec } from '../../game/minigames/types';
import { useGameStore } from '../../state/gameStore';
import { CountGame } from './CountGame';
import { BoxGame, PickGame, TapeGame } from './PackGames';
import { ScanGame } from './ScanGame';
import { useGameLoop } from './shared';
import { ConveyorGame, SlotGame } from './TimingGames';

const RESULT_SECONDS = 0.9;

function Game({ spec, onDone }: { spec: MiniGameSpec; onDone: (r: MiniGameResult) => void }) {
  switch (spec.kind) {
    case 'scan':
      return <ScanGame spec={spec} onDone={onDone} />;
    case 'count':
      return <CountGame spec={spec} onDone={onDone} />;
    case 'conveyor':
      return <ConveyorGame spec={spec} onDone={onDone} />;
    case 'slot':
      return <SlotGame spec={spec} onDone={onDone} />;
    case 'pick':
      return <PickGame spec={spec} onDone={onDone} />;
    case 'box':
      return <BoxGame spec={spec} onDone={onDone} />;
    case 'tape':
      return <TapeGame spec={spec} onDone={onDone} />;
  }
}

/** Grade and points, then on to the work step. Waits while the center is locked, like the games. */
function Result({ result }: { result: MiniGameResult }) {
  useGameLoop((t) => t >= RESULT_SECONDS && miniGames.finish(result));
  return (
    <div className={`grade-flash grade-${result.grade}`} data-grade={result.grade}>
      <strong>{GRADE_LABEL[result.grade]}</strong>
      <span>+{result.points}점</span>
      <small>{result.note}</small>
    </div>
  );
}

/**
 * The mini-game of the current work step, over the 3D view. The result is shown briefly (grade and
 * points), then handed to the interaction system, which applies the step.
 */
export function MiniGameOverlay() {
  const spec = useGameStore((s) => s.minigame);
  const [result, setResult] = useState<MiniGameResult | null>(null);

  useEffect(() => setResult(null), [spec]);

  if (!spec) return null;
  const meta = MINIGAME_META[spec.kind];
  const done = (r: MiniGameResult) => {
    if (!result) setResult(r);
  };

  return (
    <div className="overlay minigame-overlay" data-ui onContextMenu={(e) => e.preventDefault()}>
      <div className="panel minigame" data-minigame={spec.kind}>
        <div className="row between minigame-head">
          <span className="row gap">
            <span className="badge badge-live">{meta.name}</span>
            <strong>{spec.title}</strong>
          </span>
          <button type="button" className="mg-close" onMouseDown={(e) => e.preventDefault()} onClick={() => miniGames.cancel()} title="작업 중단 (Esc)">
            Esc 중단
          </button>
        </div>
        <p className="minigame-how">{meta.how}</p>
        <div className={result ? 'minigame-body frozen' : 'minigame-body'}>
          <Game key={`${spec.kind}-${spec.seed}`} spec={spec} onDone={done} />
        </div>
        {result && <Result result={result} />}
      </div>
    </div>
  );
}
