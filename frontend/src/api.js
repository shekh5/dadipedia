// All backend calls. With VITE_USE_MOCK=1 everything is answered locally from mock/recipe_demo.json.
import mockRecipe from "./mock/recipe_demo.json";

const API = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
export const USE_MOCK = import.meta.env.VITE_USE_MOCK === "1";

let mockVideoUrl = "";

async function call(path, options = {}) {
  const res = await fetch(`${API}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch { /* not JSON */ }
    const error = new Error(detail);
    error.status = res.status;
    throw error;
  }
  return res.json();
}

// PUT a file to a presigned S3 URL with progress (fetch has no upload progress, XHR does).
export function putToS3(url, file, contentType, onProgress, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(signal.reason);
    const xhr = new XMLHttpRequest();
    const abort = () => xhr.abort();
    const cleanup = () => signal?.removeEventListener("abort", abort);
    xhr.open("PUT", url);
    xhr.setRequestHeader("Content-Type", contentType);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total);
    xhr.onload = () => { cleanup(); xhr.status >= 200 && xhr.status < 300 ? resolve() : reject(new Error(`Upload failed: ${xhr.status}`)); };
    xhr.onerror = () => { cleanup(); reject(new Error("Upload failed (network or S3 CORS)")); };
    xhr.onabort = () => { cleanup(); reject(new DOMException("Upload cancelled", "AbortError")); };
    signal?.addEventListener("abort", abort, { once: true });
    xhr.send(file);
  });
}

export async function createAndUpload({ title, cookNote, file }, onProgress, signal) {
  if (USE_MOCK) {
    for (let p = 0; p <= 1; p += 0.25) {
      signal?.throwIfAborted();
      onProgress(p);
      await new Promise((r) => setTimeout(r, 150));
    }
    signal?.throwIfAborted();
    if (mockVideoUrl) URL.revokeObjectURL(mockVideoUrl);
    mockVideoUrl = URL.createObjectURL(file);
    return mockRecipe.recipe_id;
  }
  // The backend signs the upload URL for video/mp4, so the PUT must send exactly that.
  const { recipe_id, upload_url } = await call("/recipes", {
    method: "POST",
    signal,
    body: JSON.stringify({ title, cook_note: cookNote || null }),
  });
  await putToS3(upload_url, file, "video/mp4", onProgress, signal);
  signal?.throwIfAborted();
  // Once processing is requested it may continue on the server even if the page closes.
  await call(`/recipes/${recipe_id}/process`, { method: "POST", signal });
  return recipe_id;
}

export async function listRecipes() {
  if (USE_MOCK) {
    const timers = mock.steps.filter((s) => s.timer).map((s) => s.timer.high);
    return [{ recipe_id: mock.recipe_id, title: mock.title, status: "ready", step_count: mock.steps.length,
      cook_minutes: timers.length ? timers.reduce((a, b) => a + b, 0) : null, open_questions: mock.ask_dadi.length,
      cover_time: mock.steps[2]?.start || 0, video_url: mockVideoUrl || import.meta.env.VITE_MOCK_VIDEO_URL || null }];
  }
  return call("/recipes");
}

export async function getRecipe(id) {
  if (USE_MOCK) {
    if (id !== mock.recipe_id) throw Object.assign(new Error("Recipe not found"), { status: 404 });
    return { ...mock, flags: mock.flags.map((f) => ({ ...f })), ask_dadi: [...mock.ask_dadi], video_url: mockVideoUrl || import.meta.env.VITE_MOCK_VIDEO_URL || "" };
  }
  return call(`/recipes/${id}`);
}

const mmss = (t) => `${Math.floor(t / 60)}:${String(Math.round(t % 60)).padStart(2, "0")}`;
const mock = { ...mockRecipe, ask_dadi: [...(mockRecipe.ask_dadi || [])], flags: mockRecipe.flags.map((f) => ({ ...f })), dadi_answers: [] };

function mockAsk(question) {
  const q = question.toLowerCase();
  const later = mock.flags.find(f =>
    f.reason?.startsWith("Dadi ne baad mein bataya") &&
    /\b(kitn[aei]|how much|how many)\b/.test(q) &&
    f.phrase.toLowerCase().split(/\s+/).some(word => word.length > 2 && q.includes(word)));
  if (later) return { answer: later.value, step_n: later.step_n, start: later.time, end: later.time + 6,
    grounded: true, evidence: later.reason, evidence_time: null, question };
  const words = (s) => s.toLowerCase().split(/\s+/).filter((w) => w.length > 3);
  const step = mock.steps.find((s) => words(`${s.title} ${s.dadi_quote} ${s.look_for.join(" ")}`).some((w) => q.includes(w)));
  if (!step && !words(mock.title).some((w) => q.includes(w))) {
    if (!mock.ask_dadi.includes(question)) mock.ask_dadi.push(question);
    return { answer: "Ye video mein nahi hai. Dadi se poochho, maine Ask Dadi list mein jod diya.", step_n: 1, start: 0, end: 0, grounded: false, evidence: null, evidence_time: null, question };
  }
  const s = step || mock.steps[2];
  return {
    answer: s.look_for.length ? `${s.title}. Dhyan do: ${s.look_for.slice(0, 2).join(", ")}.` : s.title,
    step_n: s.n, start: s.start, end: Math.min(s.start + 12, s.end), grounded: true,
    evidence: `Dadi ne ${mmss(s.start)} pe bola: "${s.dadi_quote}"`, evidence_time: s.start, question,
  };
}

function mockDadiAnswer(question, text) {
  const m = text.match(/(\d+(?:\.\d+)?(?:\s*-\s*\d+)?)\s*(katori|cup|chammach|g|kg|litre|ml|tbsp|tsp)/i);
  const value = m ? `${m[1]} ${m[2]}` : text.split(/\s+/).slice(0, 8).join(" ");
  const topic = question.toLowerCase().split(/\s+/).filter((w) => w.length > 3);
  mock.flags.forEach((f) => {
    if (f.label !== "said" && topic.some((w) => f.phrase.toLowerCase().includes(w))) {
      Object.assign(f, { label: "said", value, reason: `Dadi ne baad mein bataya: "${text}"` });
    }
  });
  mock.ask_dadi = mock.ask_dadi.filter((x) => x !== question);
  mock.dadi_answers = [...mock.dadi_answers.filter((a) => a.question !== question), { question, answer: text, value }];
  return getRecipe(mock.recipe_id);
}

export async function ask(id, question) {
  if (USE_MOCK) return mockAsk(question);
  const res = await call(`/recipes/${id}/ask`, { method: "POST", body: JSON.stringify({ question }) });
  return { ...res, question };
}

async function uploadAudio(blob) {
  if (!blob.type.startsWith("audio/webm")) throw new Error("Voice recording needs WebM support. Type your question instead.");
  // The backend signs the audio upload URL for audio/webm.
  const { audio_key, upload_url } = await call("/audio-url", { method: "POST" });
  await putToS3(upload_url, blob, "audio/webm");
  return audio_key;
}

export async function askByVoice(id, blob) {
  if (USE_MOCK) return mockAsk("doodh kab daalna hai");
  const audio_key = await uploadAudio(blob);
  const res = await call(`/recipes/${id}/ask`, { method: "POST", body: JSON.stringify({ audio_key }) });
  return { ...res, question: res.question || "(voice question)" };
}

// Dadi answers an Ask-Dadi question; returns the updated recipe.
export async function dadiAnswer(id, question, { text, blob }) {
  if (USE_MOCK) return mockDadiAnswer(question, text || "ek katori");
  const body = text ? { question, text } : { question, audio_key: await uploadAudio(blob) };
  return call(`/recipes/${id}/dadi-answer`, { method: "POST", body: JSON.stringify(body) });
}

export const LANGS = [
  ["", "Hinglish"],
  ["en", "English"],
  ["hi", "हिंदी"],
  ["ta", "தமிழ்"],
  ["bn", "বাংলা"],
  ["mr", "मराठी"],
  ["gu", "ગુજરાતી"],
];

export async function translateRecipe(id, lang) {
  if (USE_MOCK) return getRecipe(id);
  return call(`/recipes/${id}/translate?lang=${encodeURIComponent(lang)}`);
}
