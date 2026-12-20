import { useState } from "react";
import { createAndUpload } from "../api.js";

const MAX_MB = 300;

export default function UploadPage() {
  const [title, setTitle] = useState("Dadi's Gajar ka Halwa");
  const [cookNote, setCookNote] = useState("");
  const [file, setFile] = useState(null);
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState("");

  async function submit(e) {
    e.preventDefault();
    if (!file) return setError("Pehle video chuniye (mp4).");
    if (file.size > MAX_MB * 1024 * 1024) return setError(`Video ${MAX_MB} MB se chhota hona chahiye.`);
    setError("");
    setProgress(0);
    try {
      const id = await createAndUpload({ title, cookNote, file }, setProgress);
      window.location.hash = `#/r/${id}`;
    } catch (err) {
      setError(err.message);
      setProgress(null);
    }
  }

  const busy = progress !== null;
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
      <p className="muted">Ek baar upload karo. Steps, andaaz aur clips hum bana denge.</p>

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
        <input type="file" accept="video/mp4" onChange={(e) => setFile(e.target.files[0] || null)} disabled={busy} />
        <span>{file ? `${file.name} · ${(file.size / 1e6).toFixed(1)} MB` : "Video chuniye (mp4, 5 min tak)"}</span>
      </label>

      {busy && (
        <div className="progress" aria-label="upload progress">
          <div style={{ width: `${Math.round(progress * 100)}%` }} />
          <span>{progress < 1 ? `Upload ho raha hai… ${Math.round(progress * 100)}%` : "Upload ho gaya, processing shuru…"}</span>
        </div>
      )}
      {error && <p className="error">{error}</p>}

      <button className="primary big" disabled={busy}>
        {busy ? "Ruko zara…" : "Upload karo"}
      </button>
    </form>
    </>
  );
}
