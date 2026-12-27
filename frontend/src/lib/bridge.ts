import type { FrontendCommand, SidebarEvent } from "./types";

declare global {
  function pycmd(cmd: string): void;
  interface Window {
    AnkiSidebar?: {
      onEvent: (event: SidebarEvent) => void;
    };
  }
}

type EventListener = (event: SidebarEvent) => void;

let listener: EventListener | null = null;
const pendingQueue: SidebarEvent[] = [];

function dispatchEvent(event: SidebarEvent): void {
  if (!event || !event.type) return;
  if (listener) {
    listener(event);
  } else {
    pendingQueue.push(event);
  }
}

export function initBridge(): void {
  window.AnkiSidebar = { onEvent: dispatchEvent };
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
    pycmd("sidebar:" + JSON.stringify(payload));
  }
}

export function hasPycmd(): boolean {
  return typeof pycmd === "function";
}
