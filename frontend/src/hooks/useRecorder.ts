// Records one short clip. Tap to start, tap to stop; stops by itself at the limit.
// The microphone is released after every recording and when the screen closes.

import { useCallback, useEffect, useRef, useState } from "react";
import { player } from "./player";

export const MAX_SECONDS = 25;
export const COUNTDOWN_FROM = 20;
const TYPES = ["audio/webm;codecs=opus", "audio/mp4"];

export type RecorderState = "idle" | "starting" | "recording";
export type RecorderError = "denied" | "noMic" | "unsupported" | "failed";

export interface Recorder {
  state: RecorderState;
  start: () => void;
  stop: () => void;
  cancel: () => void;
  blob: Blob | null;
  error: RecorderError | null;
  seconds: number;
  /** Sound level, 0 to 1. */
  level: number;
}

export function errorFor(e: unknown): RecorderError {
  const name = e instanceof Error || e instanceof DOMException ? e.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "denied";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "noMic";
  return "failed";
}

function supportedType(): string | null {
  if (typeof MediaRecorder === "undefined" || !navigator.mediaDevices?.getUserMedia) return null;
  return TYPES.find((t) => MediaRecorder.isTypeSupported(t)) ?? null;
}

export function useRecorder(): Recorder {
  const [state, setState] = useState<RecorderState>("idle");
  const [blob, setBlob] = useState<Blob | null>(null);
  const [error, setError] = useState<RecorderError | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [level, setLevel] = useState(0);

  // Each start gets a number, so a late answer from an old one is ignored.
  const session = useRef(0);
  const finish = useRef<((keep: boolean) => void) | null>(null);

  const cancel = useCallback(() => {
    session.current += 1;
    finish.current?.(false);
    finish.current = null;
    setState("idle");
  }, []);

  const stop = useCallback(() => {
    finish.current?.(true);
    finish.current = null;
  }, []);

  const start = useCallback(async () => {
    session.current += 1;
    finish.current?.(false);
    finish.current = null;
    const id = session.current;
    player.stop(); // so Bro isn't recorded
    setBlob(null);
    setError(null);
    setSeconds(0);
    setLevel(0);

    const type = supportedType();
    if (!type) {
      setError("unsupported");
      setState("idle");
      return;
    }
    setState("starting");

    let stream: MediaStream | null = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      if (session.current !== id) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const live = stream;
      const recorder = new MediaRecorder(live, { mimeType: type });
      const chunks: Blob[] = [];
      let keep = false;

      let context: AudioContext | null = null;
      let analyser: AnalyserNode | null = null;
      try {
        context = new AudioContext();
        analyser = context.createAnalyser();
        analyser.fftSize = 512;
        context.createMediaStreamSource(live).connect(analyser);
      } catch {
        analyser = null; // no level meter; recording still works
      }
      const samples = new Uint8Array(512);

      const startedAt = Date.now();
      const timer = window.setInterval(() => {
        const elapsed = (Date.now() - startedAt) / 1000;
        setSeconds(elapsed);
        if (analyser) {
          analyser.getByteTimeDomainData(samples);
          const power = samples.reduce((sum, v) => sum + ((v - 128) / 128) ** 2, 0) / samples.length;
          setLevel(Math.min(1, Math.sqrt(power) * 4));
        }
        if (elapsed >= MAX_SECONDS - 0.1) stop();
      }, 100);

      const release = () => {
        window.clearInterval(timer);
        live.getTracks().forEach((t) => t.stop());
        void context?.close().catch(() => {});
      };

      recorder.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
      recorder.onstop = () => {
        release();
        if (!keep || session.current !== id) return;
        setState("idle");
        if (chunks.length) setBlob(new Blob(chunks, { type }));
        else setError("failed");
      };
      recorder.onerror = () => {
        release();
        if (session.current !== id) return;
        finish.current = null;
        setState("idle");
        setError("failed");
      };
      finish.current = (k) => {
        keep = k;
        if (recorder.state !== "inactive") recorder.stop();
        else release();
      };
      recorder.start();
      setState("recording");
    } catch (e) {
      stream?.getTracks().forEach((t) => t.stop());
      if (session.current !== id) return;
      setState("idle");
      setError(errorFor(e));
    }
  }, [stop]);

  useEffect(() => () => {
    session.current += 1;
    finish.current?.(false);
    finish.current = null;
  }, []);

  return { state, start: () => void start(), stop, cancel, blob, error, seconds, level };
}
