import { useEffect, useState } from "react";
import { listRecipes, USE_MOCK } from "../api.js";

const STATUS = { ready: "Taiyaar", transcribing: "Sun rahe hain…", analysing: "Steps ban rahe hain…" };

// Home: every family recipe as a card. Upload a new video -> it shows up here when processed.
export default function LibraryPage() {
  const [recipes, setRecipes] = useState(null);
  const [error, setError] = useState("");
  const [q, setQ] = useState("");

  useEffect(() => {
    let stop = false;
    let timer;
    async function load() {
      try {
        const rows = await listRecipes();
        if (stop) return;
        setRecipes(rows);
        setError("");
        // keep refreshing while something is still being processed
        if (rows.some((r) => r.status !== "ready")) timer = setTimeout(load, 5000);
      } catch (e) {
        if (!stop) setError(e.message);
      }
    }
    load();
    return () => { stop = true; clearTimeout(timer); };
  }, []);

  const shown = (recipes || []).filter((r) => r.title.toLowerCase().includes(q.trim().toLowerCase()));

  return (
    <div className="library">
      <section className="card festive hero">
        <div>
          <h1>Dadi ki rasoi ❄️</h1>
          <p className="muted">{USE_MOCK ? "Demo mode: explore the sample halwa recipe and play a local video." : "Sardiyon ki recipes, Dadi ki zubaani. Ek video daalo; steps, andaaz, timers aur clips khud ban jaate hain."}</p>
        </div>
        <a className="button primary big-cta" href="#/new">➕ Nayi recipe video</a>
      </section>

      {recipes && recipes.length > 3 && (
        <input className="search" aria-label="Search recipes" value={q} onChange={(e) => setQ(e.target.value)} placeholder="🔍 Recipe dhoondo… (halwa, laddoo)" />
      )}

      {error && <p className="error">{error}</p>}
      {!recipes && !error && <p className="muted">Recipes aa rahi hain…</p>}
      {recipes?.length > 0 && !shown.length && <p className="muted" role="status">Koi matching recipe nahi mili.</p>}
      {recipes && !recipes.length && (
        <div className="card empty">
          <h2>Abhi koi recipe nahi</h2>
          <p>Dadi ka pehla video daaliye, jaise gajar ka halwa ya til ke laddoo.</p>
          <a className="button primary" href="#/new">➕ Pehli recipe daalo</a>
        </div>
      )}

      <div className="grid">
        {shown.map((r) => (
          <a key={r.recipe_id} className="recipe-card" href={`#/r/${r.recipe_id}`}>
            <div className="cover">
              {r.video_url ? (
                <video src={`${r.video_url}#t=${r.cover_time}`} preload="metadata" muted playsInline />
              ) : (
                <span className="cover-emoji">🍲</span>
              )}
              <span className={`status-pill ${r.status}`}>{STATUS[r.status] || r.status}</span>
            </div>
            <div className="card-body">
              <h3>{r.title}</h3>
              <p className="muted small">
                {r.status === "ready" ? (
                  <>
                    {r.step_count} steps
                    {r.cook_minutes ? ` · ⏱ ~${r.cook_minutes} min` : ""}
                    {r.open_questions ? ` · 🙏 ${r.open_questions} sawaal Dadi se` : " · ✓ sab pata hai"}
                  </>
                ) : "2–3 minute mein taiyaar"}
              </p>
            </div>
          </a>
        ))}
      </div>
    </div>
  );
}
