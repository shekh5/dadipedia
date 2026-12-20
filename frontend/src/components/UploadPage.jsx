import { useEffect, useRef, useState } from "react";
import { createAndUpload, USE_MOCK } from "../api.js";

const MAX_MB = 300;
const MAX_SECONDS = 300;

async function validateVideo(file, signal) {
  if (!/\.mp4$/i.test(file.name) || (file.type && file.type !== "video/mp4"))
    throw new Error("MP4 video chuniye.");
  if (file.size > MAX_MB * 1024 * 1024)
    throw new Error(`Video ${MAX_MB} MB se chhota hona chahiye.`);
  const video = document.createElement("video");
  const url = URL.createObjectURL(file);
  try {
    await new Promise((resolve, reject) => {
      const finish = (error) => {
        clearTimeout(timeout);
        signal.removeEventListener("abort", aborted);
        video.onloadedmetadata = null;
        video.onerror = null;
        error ? reject(error) : resolve();
      };
      const aborted = () => finish(signal.reason);
      const timeout = setTimeout(() => finish(new Error("Video ki details nahi milin. Doosra MP4 chuniye.")), 10000);
      video.onloadedmetadata = () => finish();
      video.onerror = () => finish(new Error("Video khul nahi raha. Valid MP4 chuniye."));
      signal.addEventListener("abort", aborted, { once: true });
      video.preload = "metadata";
      video.src = url;
    });
    if (!Number.isFinite(video.duration) || video.duration <= 0 || !video.videoWidth)
      throw new Error("Valid MP4 video chuniye.");
    if (video.duration > MAX_SECONDS) throw new Error("Video 5 minute ya usse chhota hona chahiye.");
  } finally {
    video.removeAttribute("src");
    video.load();
    URL.revokeObjectURL(url);
  }
}

export default function UploadPage() {
  const [title, setTitle] = useState("Dadi's Gajar ka Halwa");
  const [cookNote, setCookNote] = useState("");
  const [file, setFile] = useState(null);
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState("");
  const [phase, setPhase] = useState("");
  const operation = useRef(null);
  useEffect(() => () => operation.current?.abort(), []);

  async function submit(e) {
    e.preventDefault();
    if (operation.current) return;
    if (!title.trim()) return setError("Recipe ka naam likhiye.");
    if (!file) return setError("Pehle video chuniye (mp4).");
    setError("");
    const controller = new AbortController();
    operation.current = controller;
    setPhase("checking");
    try {
      await validateVideo(file, controller.signal);
      controller.signal.throwIfAborted();
      setPhase("uploading");
      setProgress(0);
      const id = await createAndUpload({ title: title.trim(), cookNote, file }, setProgress, controller.signal);
      controller.signal.throwIfAborted();
      window.location.hash = `#/r/${id}`;
    } catch (err) {
      setError(controller.signal.aborted ? "Upload cancel ho gaya. Dobara try kar sakte hain." : err.message);
    } finally {
      operation.current = null;
      setProgress(null);
      setPhase("");
    }
  }

  const busy = Boolean(phase);
  return (
    <>
    <section className="card festive">
      <h2>❄️ Sardiyon ki recipes</h2>
      <p>
        Lohri ki gajak, Sankranti ke til ke laddoo, Christmas ka plum cake… aur Dadi ka gajar ka halwa.
        Ye recipes kisi kitaab mein nahi, Dadi ke haath mein hain. Ek video, aur woh hamesha ke liye family ki ho jaati hain.
      </p>
      <ul className="how">
        <li>🎥 Dadi ka video daalo</li>
        <li>📝 Steps, andaaz aur timers khud ban jaate hain</li>
        <li>🙌 Cook karte waqt bolke poochho: “Dadi, agla step”</li>
      </ul>
    </section>
    <form className="card upload" onSubmit={submit}>
      <h1>Dadi ka video daaliye</h1>
      <p className="muted">{USE_MOCK ? "Demo mode: selected video plays locally with the predefined halwa recipe. Video analysis is disabled; refresh clears the selection." : "Ek baar upload karo. Steps, andaaz aur clips hum bana denge."}</p>

      <label>
        Recipe ka naam
        <input value={title} onChange={(e) => setTitle(e.target.value)} required disabled={busy} />
      </label>

      <label>
        Cook's note <span className="muted">(optional)</span>
        <input
          value={cookNote}
          placeholder="meri chhoti steel ki katori ≈ 150 ml"
          onChange={(e) => setCookNote(e.target.value)}
          disabled={busy}
        />
      </label>

      <label className="file">
        <input type="file" accept="video/mp4,.mp4" aria-label="Select MP4 video" onChange={(e) => { setFile(e.target.files[0] || null); setError(""); }} disabled={busy} />
        <span>{file ? `${file.name} · ${(file.size / 1e6).toFixed(1)} MB` : "Video chuniye (mp4, 5 min tak)"}</span>
      </label>

      {phase === "checking" && <p role="status">Video check ho raha hai…</p>}
      {progress !== null && (
        <div className="progress" aria-label="upload progress">
          <div style={{ width: `${Math.round(progress * 100)}%` }} />
          <span>{progress < 1 ? `${USE_MOCK ? "Video taiyaar ho raha hai" : "Upload ho raha hai"}… ${Math.round(progress * 100)}%` : USE_MOCK ? "Demo khul raha hai…" : "Processing request bhej rahe hain…"}</span>
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}

      <button className="primary big" disabled={busy}>
        {busy ? "Ruko zara…" : "Upload karo"}
      </button>
      {busy && (progress === null || progress < 1) && <button className="big ghost" type="button" onClick={() => operation.current?.abort()}>Cancel upload</button>}
    </form>
    </>
  );
}
