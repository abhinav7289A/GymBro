// One audio player for the whole app: starting one sound stops any other.

import { useSyncExternalStore } from "react";

/** blocked: the browser refused automatic play, so a tap is needed. */
export type PlayerStatus = "idle" | "loading" | "playing" | "paused" | "blocked" | "error";
export interface PlayerState { url: string | null; status: PlayerStatus; time: number; duration: number }

const IDLE: PlayerState = { url: null, status: "idle", time: 0, duration: 0 };
let state = IDLE;
let element: HTMLAudioElement | null = null;
const listeners = new Set<() => void>();

function set(patch: Partial<PlayerState>) {
  state = { ...state, ...patch };
  listeners.forEach((fn) => fn());
}

function audio(): HTMLAudioElement {
  if (element) return element;
  const el = new Audio();
  const when = (event: string, fn: () => void) => el.addEventListener(event, () => { if (state.url) fn(); });
  when("playing", () => set({ status: "playing" }));
  when("waiting", () => set({ status: "loading" }));
  when("pause", () => { if (state.status === "playing" || state.status === "loading") set({ status: "paused" }); });
  when("ended", () => set({ status: "idle", time: 0 }));
  when("error", () => set({ status: "error" }));
  when("timeupdate", () => { if (!el.ended) set({ time: el.currentTime }); });
  when("durationchange", () => set({ duration: Number.isFinite(el.duration) ? el.duration : 0 }));
  element = el;
  return el;
}

export const player = {
  play(url: string) {
    const el = audio();
    if (state.url !== url || state.status === "error") {
      set({ url, status: "loading", time: 0, duration: 0 });
      el.src = url;
    } else {
      set({ status: "loading" });
    }
    el.play().catch((e: unknown) => {
      const name = e instanceof DOMException ? e.name : "";
      if (state.url !== url || name === "AbortError") return; // replaced or stopped
      set({ status: name === "NotAllowedError" ? "blocked" : "error" });
    });
  },
  pause() {
    element?.pause();
  },
  seek(seconds: number) {
    if (element && state.url) {
      element.currentTime = seconds;
      set({ time: seconds });
    }
  },
  stop() {
    if (!element || !state.url) return;
    set(IDLE);
    element.pause();
    element.removeAttribute("src");
    element.load();
  },
};

/** Safari only lets a page start sound later if the same element first played during a tap. */
const SILENCE = "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA";
export function unlockAudioOnFirstTap() {
  document.addEventListener("click", () => {
    if (state.url) return;
    const el = audio();
    el.src = SILENCE;
    el.play().catch(() => {});
  }, { capture: true, once: true });
}

const subscribe = (fn: () => void) => {
  listeners.add(fn);
  return () => { listeners.delete(fn); };
};

/** The state of one sound. Idle while another sound is playing. */
export function usePlayer(url: string | null): PlayerState {
  const s = useSyncExternalStore(subscribe, () => state);
  return url !== null && s.url === url ? s : IDLE;
}
