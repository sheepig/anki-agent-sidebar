import type { FrontendCommand, SidderEvent } from "./types";

declare global {
  function pycmd(cmd: string): void;
  interface Window {
    AnkiSidder?: {
      onEvent: (event: SidderEvent) => void;
    };
  }
}

type EventListener = (event: SidderEvent) => void;

let listener: EventListener | null = null;
const pendingQueue: SidderEvent[] = [];

function dispatchEvent(event: SidderEvent): void {
  if (!event || !event.type) return;
  if (listener) {
    listener(event);
  } else {
    pendingQueue.push(event);
  }
}

export function initBridge(): void {
  window.AnkiSidder = { onEvent: dispatchEvent };
}

export function subscribeEvents(cb: EventListener): () => void {
  listener = cb;
  while (pendingQueue.length > 0) {
    const next = pendingQueue.shift();
    if (next) cb(next);
  }
  return () => {
    if (listener === cb) {
      listener = null;
    }
  };
}

export function sendToPython(payload: FrontendCommand): void {
  if (typeof pycmd === "function") {
    pycmd("sidder:" + JSON.stringify(payload));
  }
}

export function hasPycmd(): boolean {
  return typeof pycmd === "function";
}
