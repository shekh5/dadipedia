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
    throw new Error(detail);
  }
  return res.json();
}

// PUT a file to a presigned S3 URL with progress (fetch has no upload progress, XHR does).
export function putToS3(url, file, contentType, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    xhr.setRequestHeader("Content-Type", contentType);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total);
    xhr.onload = () => (xhr.status < 300 ? resolve() : reject(new Error(`Upload failed: ${xhr.status}`)));
    xhr.onerror = () => reject(new Error("Upload failed (network or S3 CORS)"));
    xhr.send(file);
  });
}

export async function createAndUpload({ title, cookNote, file }, onProgress) {
  if (USE_MOCK) {
    mockVideoUrl = URL.createObjectURL(file);
    for (let p = 0; p <= 1; p += 0.25) { onProgress(p); await new Promise((r) => setTimeout(r, 150)); }
    return mockRecipe.recipe_id;
  }
  // The backend signs the upload URL for video/mp4, so the PUT must send exactly that.
  const { recipe_id, upload_url } = await call("/recipes", {
    method: "POST",
    body: JSON.stringify({ title, cook_note: cookNote || null }),
  });
  await putToS3(upload_url, file, "video/mp4", onProgress);
  await call(`/recipes/${recipe_id}/process`, { method: "POST" });
  return recipe_id;
}

export async function getRecipe(id) {
  if (USE_MOCK) return { ...mockRecipe, video_url: mockVideoUrl || import.meta.env.VITE_MOCK_VIDEO_URL || "" };
  return call(`/recipes/${id}`);
}

function mockAsk(question) {
  const q = question.toLowerCase();
  const step = mockRecipe.steps.find((s) =>
    `${s.title} ${s.dadi_quote} ${s.look_for.join(" ")}`.toLowerCase().split(/\s+/).some((w) => w.length > 3 && q.includes(w)),
  ) || mockRecipe.steps[2];
  return { answer: `Dadi kehti hain: "${step.dadi_quote}"`, step_n: step.n, start: step.start, end: Math.min(step.start + 12, step.end), question, source: "mock" };
}

export async function ask(id, question) {
  if (USE_MOCK) return mockAsk(question);
  const res = await call(`/recipes/${id}/ask`, { method: "POST", body: JSON.stringify({ question }) });
  return { ...res, question };
}

export async function askByVoice(id, blob) {
  if (USE_MOCK) return mockAsk("doodh kab daalna hai");
  // The backend signs the audio upload URL for audio/webm.
  const { audio_key, upload_url } = await call("/audio-url", { method: "POST" });
  await putToS3(upload_url, blob, "audio/webm");
  const res = await call(`/recipes/${id}/ask`, { method: "POST", body: JSON.stringify({ audio_key }) });
  return { ...res, question: res.question || "(voice question)" };
}
