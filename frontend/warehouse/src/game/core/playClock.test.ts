import { expect, it } from 'vitest';
import { PlayClock } from './playClock';

it('leaves out the time the center was locked', () => {
  let t = 1000;
  const clock = new PlayClock(() => t);
  const start = clock.now();
  t += 5;
  clock.pause();
  t += 60;
  clock.pause(); // still the same lock
  expect([clock.paused, clock.now() - start]).toEqual([true, 5]);
  t += 60;
  clock.resume();
  clock.resume();
  t += 3;
  expect([clock.paused, clock.now() - start]).toEqual([false, 8]);
});
