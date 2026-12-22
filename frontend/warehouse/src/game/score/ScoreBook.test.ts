import { describe, expect, it } from 'vitest';
import { makeResult } from '../minigames/types';
import { CANCEL_PENALTY, gradeFor, jobBase, jobPar, ScoreBook, SPEED_BONUS } from './ScoreBook';

const game = (accuracy: number) => makeResult('scan', accuracy, 0, 1);

describe('ScoreBook', () => {
  it('base points and par time grow with the size of the work', () => {
    expect(jobBase('PICKING', { lines: 3 })).toBeGreaterThan(jobBase('PICKING', { lines: 1 }));
    expect(jobBase('SHIPPING', { parcels: 3 })).toBeGreaterThan(3 * jobBase('SHIPPING', { parcels: 1 }));
    expect(jobPar('SHIPPING', { parcels: 3 })).toBeGreaterThan(jobPar('SHIPPING', { parcels: 1 }));
    expect(gradeFor(0.95)).toBe('S');
    expect(gradeFor(0.2)).toBe('D');
  });

  it('a fast, clean job with perfect mini-games is an S', () => {
    const book = new ScoreBook();
    book.startJob('PUTAWAY', 0);
    book.addGame(game(1));
    book.addCarry(4, true);
    const score = book.finishJob('PUTAWAY', 20, {}, '적치');
    expect(score.grade).toBe('S');
    expect(score.speed).toBe(SPEED_BONUS);
    expect(score.balance).toBe(100);
    expect(score.total).toBe(Math.round((100 + 100 + 100 + SPEED_BONUS) * 1.1));
    expect(book.combo).toBe(1);
    expect(book.total).toBe(score.total);
  });

  it('mistakes cost points and break the combo', () => {
    const book = new ScoreBook();
    for (let i = 0; i < 3; i += 1) {
      book.startJob('PACKING', i * 100);
      book.addGame(game(1));
      book.finishJob('PACKING', i * 100 + 10, {}, '포장');
    }
    expect(book.combo).toBe(3);
    book.startJob('SHIPPING', 1000);
    book.addGame(game(0.9));
    expect(book.addMistake('WRONG_DOCK')).toBe(true);
    const score = book.finishJob('SHIPPING', 1020, { parcels: 1 }, '출고');
    expect(score.penalty).toBe(30);
    expect(score.multiplier).toBe(1);
    expect(book.combo).toBe(0);
    // Without an open job a mistake is not counted.
    expect(book.addMistake('WRONG_DOCK')).toBe(false);
  });

  it('balance counts only for heavy carries, slow jobs lose the speed bonus', () => {
    const book = new ScoreBook();
    book.startJob('INBOUND_RECEIVE', 0);
    book.addCarry(1, false);
    const light = book.finishJob('INBOUND_RECEIVE', 200, {}, '입고');
    expect(light.balance).toBeNull();
    expect(light.speed).toBe(0);
    book.startJob('INBOUND_RECEIVE', 0);
    book.addCarry(3, true);
    book.addCarry(1, false);
    expect(book.finishJob('INBOUND_RECEIVE', 60, {}, '입고').balance).toBe(75);
  });

  it('a mini-game played before the job started (the dock scan) belongs to that job', () => {
    const book = new ScoreBook();
    book.addGame(game(1));
    book.startJob('INBOUND_RECEIVE', 0);
    book.addGame(game(0.5));
    const score = book.finishJob('INBOUND_RECEIVE', 30, {}, '입고');
    expect(score.games).toHaveLength(2);
    expect(score.skill).toBe(150);
    // A refused claim: the scan result is dropped.
    book.addGame(game(1));
    book.discardPending();
    book.startJob('PUTAWAY', 0);
    expect(book.finishJob('PUTAWAY', 30, {}, '적치').games).toHaveLength(0);
  });

  it('cancelling costs a little and resets the combo; a lost job costs nothing', () => {
    const book = new ScoreBook();
    book.startJob('PACKING', 0);
    book.finishJob('PACKING', 10, {}, '포장');
    const before = book.total;
    book.startJob('PICKING', 20);
    expect(book.cancelJob()).toBe(CANCEL_PENALTY);
    expect(book.total).toBe(before - CANCEL_PENALTY);
    expect(book.combo).toBe(0);
    book.startJob('PICKING', 30);
    book.dropJob();
    expect(book.total).toBe(before - CANCEL_PENALTY);
    expect(book.active).toBeNull();
    // Never below zero.
    const fresh = new ScoreBook();
    fresh.startJob('PICKING', 0);
    expect(fresh.cancelJob()).toBe(0);
    expect(fresh.total).toBe(0);
  });

  it('keeps per-type stats for the whole session', () => {
    const book = new ScoreBook();
    for (let i = 0; i < 60; i += 1) {
      book.startJob('PICKING', i * 100);
      book.addGame(game(i === 5 ? 1 : 0.1));
      book.finishJob('PICKING', i * 100 + 25, { lines: 1 }, '피킹');
    }
    const stats = book.stats();
    expect(stats.PICKING.count).toBe(60);
    expect(stats.PICKING.best).toBe('S');
    expect(stats.PICKING.points).toBe(book.total);
    expect(stats.SHIPPING).toEqual({ count: 0, points: 0, best: null });
    expect(book.history).toHaveLength(50);
  });
});
