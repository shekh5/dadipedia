import { useEffect, useRef, useState } from "react";

// ---------- step timers ----------
// timers: { [step_n]: { endAt, minutes, fired } }. Fires onFire(step_n) once when time is up.
// Demo trick: add "?fast" to the URL hash (e.g. #/r/r_testgajar?fast) and 1 minute = 1 second.
export function useTimers(onFire) {
  const [timers, setTimers] = useState({});
  const [now, setNow] = useState(Date.now());
  const fire = useRef(onFire);
  fire.current = onFire;

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    const due = Object.entries(timers).filter(([, t]) => !t.fired && t.endAt <= now);
    if (!due.length) return;
    setTimers((prev) => {
      const next = { ...prev };
      due.forEach(([n]) => { next[n] = { ...next[n], fired: true }; });
      return next;
    });
    due.forEach(([n]) => fire.current?.(Number(n)));
  }, [now, timers]);

  const minuteMs = window.location.hash.includes("fast") ? 1000 : 60000;
  return {
    timers,
    now,
    start: (n, minutes) => setTimers((p) => ({ ...p, [n]: { endAt: Date.now() + minutes * minuteMs, minutes, fired: false } })),
    stop: (n) => setTimers((p) => { const next = { ...p }; delete next[n]; return next; }),
  };
}

// ---------- step thumbnails ----------
// A hidden <video> seeks to each step and draws the frame on a canvas. Needs S3 CORS for GET
// (infra/cors.json); if the canvas is "tainted" we simply show no thumbnails.
export function useThumbnails(url, points) {
  const [thumbs, setThumbs] = useState({});
  const key = JSON.stringify(points);

  useEffect(() => {
    setThumbs({});
    if (!url || !points.length) return undefined;
    let cancelled = false;
    let i = 0;
    const v = document.createElement("video");
    v.crossOrigin = "anonymous";
    v.muted = true;
    v.preload = "auto";
    const canvas = document.createElement("canvas");

    const next = () => {
      while (i < points.length && (points[i].t < 0 || points[i].t >= v.duration)) i += 1;
      if (cancelled || i >= points.length) return;
      v.currentTime = points[i].t;
    };
    v.addEventListener("loadedmetadata", () => {
      canvas.width = 240;
      canvas.height = Math.round(240 * ((v.videoHeight || 9) / (v.videoWidth || 16)));
      next();
    });
    v.addEventListener("seeked", () => {
      if (cancelled) return;
      try {
        canvas.getContext("2d").drawImage(v, 0, 0, canvas.width, canvas.height);
        const img = canvas.toDataURL("image/jpeg", 0.7);
        const n = points[i].n;
        setThumbs((p) => ({ ...p, [n]: img }));
      } catch (e) {
        console.warn("thumbnails off:", e.message);
        cancelled = true; // cross-origin frame: no thumbnails, everything else still works
        return;
      }
      i += 1;
      next();
    });
    v.addEventListener("error", () => { console.warn("thumbnails off: video error", v.error?.code); cancelled = true; });
    v.src = url;

    return () => {
      cancelled = true;
      v.removeAttribute("src");
      v.load();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, key]);

  return thumbs;
}

// ---------- recording (Dadi's voice answers) ----------
export async function recordAudio(maxMs = 15000, signal) {
  if (!globalThis.MediaRecorder?.isTypeSupported("audio/webm"))
    throw new Error("WebM microphone recording is unavailable. Please type instead.");
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const release = () => stream.getTracks().forEach(t => t.stop());
  const type = "audio/webm";
  let rec;
  try {
    signal?.throwIfAborted();
    rec = new MediaRecorder(stream, { mimeType: type });
    rec.start();
  } catch (error) {
    release();
    throw error;
  }
  const parts = [];
  rec.ondataavailable = (e) => e.data.size && parts.push(e.data);
  const stop = () => { if (rec.state === "recording") rec.stop(); };
  const abort = () => { stop(); release(); };
  const timer = setTimeout(stop, maxMs);
  const done = new Promise((resolve, reject) => {
    const cleanup = () => {
      clearTimeout(timer);
      signal?.removeEventListener("abort", abort);
      release();
    };
    rec.onstop = () => {
      cleanup();
      if (signal?.aborted) reject(signal.reason);
      else resolve(new Blob(parts, { type }));
    };
    rec.onerror = (event) => { cleanup(); reject(event.error || new Error("Recording failed")); };
  });
  signal?.addEventListener("abort", abort, { once: true });
  return { stop, done };
}
