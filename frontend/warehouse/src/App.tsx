import { useEffect } from 'react';
import { bootstrap } from './bootstrap';
import { GameCanvas } from './game/GameCanvas';
import { input, lockPointer, releasePointer } from './game/core/input';
import { miniGames } from './game/minigames/controller';
import { useGameStore } from './state/gameStore';
import { StartScreen } from './ui/StartScreen';
import { SessionLock } from './ui/center/SessionLock';
import { HUD } from './ui/hud/HUD';
import { Minimap } from './ui/minimap/Minimap';
import { PDA } from './ui/pda/PDA';
import { MiniGameOverlay } from './ui/minigame/MiniGameOverlay';
import { StatusBoard } from './ui/status/StatusBoard';

/** Global UI shortcuts (F, Tab, M, Esc). E is handled by the interaction system. */
function useShortcuts() {
  useEffect(
    () =>
      input.onAction((action) => {
        const s = useGameStore.getState();
        if (s.phase !== 'playing') return;
        // A mini-game keeps the keyboard: Esc stops it, the other shortcuts wait.
        if (s.minigame) {
          if (action === 'escape') miniGames.cancel();
          return;
        }
        switch (action) {
          // Opening a panel frees the cursor; closing it with the same key takes the mouse back.
          case 'pda':
            if (!s.pdaOpen) releasePointer();
            s.togglePda();
            if (!useGameStore.getState().pdaOpen && !useGameStore.getState().statusOpen) lockPointer(document.querySelector('canvas'));
            break;
          case 'status':
            if (!s.statusOpen) releasePointer();
            s.toggleStatus();
            if (!useGameStore.getState().pdaOpen && !useGameStore.getState().statusOpen) lockPointer(document.querySelector('canvas'));
            break;
          case 'minimap':
            s.toggleMinimap();
            break;
          case 'escape':
            if (s.pdaOpen) s.closePda();
            if (s.statusOpen) s.setStatusOpen(false);
            break;
        }
      }),
    [],
  );
}

export function App() {
  const phase = useGameStore((s) => s.phase);
  useShortcuts();
  useEffect(() => {
    input.attach();
    void bootstrap();
  }, []);

  return (
    <div className="app">
      {phase !== 'loading' && <GameCanvas />}
      {phase === 'playing' && (
        <>
          <HUD />
          <Minimap />
          <PDA />
          <StatusBoard />
          <MiniGameOverlay />
        </>
      )}
      <StartScreen />
      <SessionLock />
    </div>
  );
}
