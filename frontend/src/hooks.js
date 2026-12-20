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
    if (!url || !points.length) return undefined;
    let cancelled = false;
    let i = 0;
    const v = document.createElement("video");
    v.crossOrigin = "anonymous";
    v.muted = true;
    v.preload = "auto";
    const canvas = document.createElement("canvas");

    const next = () => {
      if (cancelled || i >= points.length) return;
      v.currentTime = Math.min(points[i].t, (v.duration || points[i].t + 1) - 0.5);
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
export async function recordAudio(maxMs = 15000) {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const type = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "audio/mp4";
  const rec = new MediaRecorder(stream, { mimeType: type });
  const parts = [];
  rec.ondataavailable = (e) => e.data.size && parts.push(e.data);
  const done = new Promise((resolve) => {
    rec.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      resolve(new Blob(parts, { type }));
    };
  });
  rec.start();
  const timer = setTimeout(() => rec.state === "recording" && rec.stop(), maxMs);
  return { stop: () => { clearTimeout(timer); if (rec.state === "recording") rec.stop(); }, done };
}
