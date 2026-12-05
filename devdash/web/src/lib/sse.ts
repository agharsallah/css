/** One EventSource for the whole app (/api/stream). Views subscribe to topics; the connection state is shown in the
 * topbar. EventSource reconnects by itself (the server sends `retry: 2000`). */

import type { Health, LogLine, TraceRow } from "./api.ts";

export interface Topics {
  trace: TraceRow;
  health: Health;
  log: LogLine;
  eval: { id: string };
}

type Listener<K extends keyof Topics> = (data: Topics[K]) => void;
type StateListener = (state: "connecting" | "live" | "down") => void;

const listeners: { [K in keyof Topics]: Set<Listener<K>> } = {
  trace: new Set(), health: new Set(), log: new Set(), eval: new Set(),
};
const stateListeners = new Set<StateListener>();
let source: EventSource | null = null;
let state: "connecting" | "live" | "down" = "connecting";

function setState(s: typeof state): void {
  state = s;
  stateListeners.forEach((l) => l(s));
}

export function connect(): void {
  if (source) return;
  source = new EventSource("/api/stream?topics=trace,health,log,eval");
  source.addEventListener("hello", () => setState("live"));
  source.addEventListener("error", () => setState(source?.readyState === EventSource.CLOSED ? "down" : "connecting"));
  for (const topic of Object.keys(listeners) as (keyof Topics)[]) {
    source.addEventListener(topic, (ev) => {
      const data = JSON.parse((ev as MessageEvent<string>).data) as never;
      (listeners[topic] as Set<(d: never) => void>).forEach((l) => l(data));
    });
  }
}

export function on<K extends keyof Topics>(topic: K, fn: Listener<K>): () => void {
  listeners[topic].add(fn);
  return () => listeners[topic].delete(fn);
}

export function onState(fn: StateListener): () => void {
  stateListeners.add(fn);
  fn(state);
  return () => stateListeners.delete(fn);
}
