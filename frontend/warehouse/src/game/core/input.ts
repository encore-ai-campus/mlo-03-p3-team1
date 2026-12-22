/**
 * Keyboard / mouse input. Uses `KeyboardEvent.code` (physical keys) so WASD keeps working while a
 * Korean IME is active. Edge-triggered actions (E, F, Tab, M, Esc) are delivered through listeners.
 */
export type GameAction = 'interact' | 'pda' | 'status' | 'minimap' | 'escape';

const ACTION_KEYS: Record<string, GameAction> = {
  KeyE: 'interact',
  KeyF: 'pda',
  Tab: 'status',
  KeyM: 'minimap',
  Escape: 'escape',
};

/**
 * Elements that keep the mouse for themselves: controls and the open panels. A press anywhere else —
 * the 3D view or a read-only HUD panel over it — turns the camera.
 */
const UI_SELECTOR = 'button, a, input, select, textarea, label, [role="button"], .pda, .status-board, [data-ui]';

/** Largest mouse step taken per event (px): some drivers / browsers report spikes under pointer lock. */
const MAX_STEP = 160;

const isUi = (target: EventTarget | null) => !!(target as Element | null)?.closest?.(UI_SELECTOR);

/**
 * Captures the mouse for camera look (Esc releases it). Prefers raw movement without OS acceleration;
 * falls back to a plain lock where unsupported. Failures (e.g. right after Esc) are ignored: the next
 * press tries again, and dragging turns the camera meanwhile.
 */
export function lockPointer(el: Element | null | undefined): void {
  if (!el || document.pointerLockElement === el || typeof el.requestPointerLock !== 'function') return;
  const plain = () => {
    try {
      void (el.requestPointerLock() as Promise<void> | undefined)?.catch?.(() => undefined);
    } catch {
      /* not allowed now */
    }
  };
  try {
    const raw = (el.requestPointerLock as (options?: { unadjustedMovement?: boolean }) => Promise<void> | undefined)({ unadjustedMovement: true });
    if (raw && typeof raw.catch === 'function') raw.catch((err: DOMException) => (err?.name === 'NotSupportedError' ? plain() : undefined));
  } catch {
    plain();
  }
}

/** Held keys: movement, plus Q / R to steady a heavy load (balance). */
/** Frees the cursor (a panel or a mini-game needs the mouse). */
export function releasePointer(): void {
  if (typeof document !== 'undefined' && document.pointerLockElement) document.exitPointerLock();
}

const MOVE_KEYS = new Set(['KeyW', 'KeyA', 'KeyS', 'KeyD', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'ShiftLeft', 'ShiftRight', 'Space', 'KeyQ', 'KeyR']);

class InputManager {
  private pressed = new Set<string>();
  private actionListeners = new Set<(a: GameAction) => void>();
  private lookDX = 0;
  private lookDY = 0;
  private wheel = 0;
  private dragging = false;
  private attached = false;
  private lookRequest: (() => void) | null = null;
  enabled = false;

  attach(): void {
    if (this.attached || typeof window === 'undefined') return;
    this.attached = true;
    window.addEventListener('keydown', this.onKeyDown);
    window.addEventListener('keyup', this.onKeyUp);
    window.addEventListener('blur', this.onBlur);
    window.addEventListener('mousemove', this.onMouseMove);
    window.addEventListener('mouseup', this.onMouseUp);
    // Capture phase: HUD panels over the canvas must not swallow the press that turns the camera.
    window.addEventListener('mousedown', this.onMouseDown, true);
    window.addEventListener('wheel', this.onWheel, { passive: false });
    window.addEventListener('contextmenu', this.onContextMenu);
  }

  /** What a press on the game view does besides drag-look (the canvas asks for pointer lock). */
  setLookRequest(request: (() => void) | null): void {
    this.lookRequest = request;
  }

  onAction(listener: (a: GameAction) => void): () => void {
    this.actionListeners.add(listener);
    return () => this.actionListeners.delete(listener);
  }

  isDown(code: string): boolean {
    return this.enabled && this.pressed.has(code);
  }

  /** Movement axes: x = strafe (right +), y = forward (+). */
  moveAxes(): { x: number; y: number } {
    const f = (this.isDown('KeyW') || this.isDown('ArrowUp') ? 1 : 0) - (this.isDown('KeyS') || this.isDown('ArrowDown') ? 1 : 0);
    const r = (this.isDown('KeyD') || this.isDown('ArrowRight') ? 1 : 0) - (this.isDown('KeyA') || this.isDown('ArrowLeft') ? 1 : 0);
    return { x: r, y: f };
  }

  get running(): boolean {
    return this.isDown('ShiftLeft') || this.isDown('ShiftRight');
  }

  get jumping(): boolean {
    return this.isDown('Space');
  }

  /** Push on a load out of balance: −1 = Q (to the left), +1 = R (to the right). */
  get lean(): number {
    return (this.isDown('KeyR') ? 1 : 0) - (this.isDown('KeyQ') ? 1 : 0);
  }

  consumeLook(): { dx: number; dy: number } {
    const out = { dx: this.lookDX, dy: this.lookDY };
    this.lookDX = 0;
    this.lookDY = 0;
    return out;
  }

  consumeWheel(): number {
    const w = this.wheel;
    this.wheel = 0;
    return w;
  }

  private isTyping(e: KeyboardEvent): boolean {
    const t = e.target as HTMLElement | null;
    return !!t && (t.tagName === 'INPUT' || t.tagName === 'SELECT' || t.tagName === 'TEXTAREA' || t.isContentEditable);
  }

  private onKeyDown = (e: KeyboardEvent) => {
    if (this.isTyping(e)) {
      if (e.code === 'Escape') (e.target as HTMLElement).blur();
      return;
    }
    if (e.code === 'Tab' || e.code === 'Space' || e.code.startsWith('Arrow')) e.preventDefault();
    if (MOVE_KEYS.has(e.code)) this.pressed.add(e.code);
    const action = ACTION_KEYS[e.code];
    if (action && !e.repeat && this.enabled) this.actionListeners.forEach((l) => l(action));
  };

  private onKeyUp = (e: KeyboardEvent) => {
    this.pressed.delete(e.code);
  };

  private onBlur = () => {
    this.pressed.clear();
    this.dragging = false;
  };

  private onMouseDown = (e: MouseEvent) => {
    if (!this.enabled || (e.button !== 0 && e.button !== 2) || isUi(e.target)) return;
    this.dragging = true;
    this.lookRequest?.();
  };

  private onWheel = (e: WheelEvent) => {
    if (!this.enabled || isUi(e.target)) return; // panels keep scrolling
    e.preventDefault();
    this.wheel += Math.sign(e.deltaY);
  };

  private onContextMenu = (e: MouseEvent) => {
    if (this.enabled && !isUi(e.target)) e.preventDefault(); // right-drag looks around
  };

  private onMouseMove = (e: MouseEvent) => {
    if (!this.enabled) return;
    if (document.pointerLockElement || this.dragging) {
      this.lookDX += Math.max(-MAX_STEP, Math.min(MAX_STEP, e.movementX));
      this.lookDY += Math.max(-MAX_STEP, Math.min(MAX_STEP, e.movementY));
    }
  };

  private onMouseUp = () => {
    this.dragging = false;
  };
}

export const input = new InputManager();
