/**
 * A value now or later. The local simulation answers synchronously (so its tests and the frame loop
 * stay synchronous); the WMS API answers with a Promise. Callers chain with `andThen` and handle both.
 */
export type Maybe<T> = T | Promise<T>;

export function isPromise<T>(value: Maybe<T>): value is Promise<T> {
  return typeof (value as { then?: unknown } | null)?.then === 'function';
}

/** (Not named `then`: a module exporting `then` is itself a thenable to `import()`.) */
export function andThen<T, R>(value: Maybe<T>, next: (v: T) => Maybe<R>): Maybe<R> {
  return isPromise(value) ? value.then(next) : next(value);
}

/** Runs the steps one after the other (each may be async) and collects their results. */
export function sequence<T, R>(items: T[], run: (item: T) => Maybe<R>): Maybe<R[]> {
  const out: R[] = [];
  const step = (i: number): Maybe<R[]> => (i >= items.length ? out : andThen(run(items[i]), (r) => (out.push(r), step(i + 1))));
  return step(0);
}
