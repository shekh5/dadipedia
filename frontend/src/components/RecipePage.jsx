import { useCallback, useEffect, useState } from "react";
import { getRecipe } from "../api.js";
import CookMode from "./CookMode.jsx";

const STAGES = [
  ["uploaded", "Video mil gaya"],
  ["transcribing", "Dadi ki baatein sun rahe hain (Transcribe)"],
  ["analysing", "Steps bana rahe hain (Bedrock agent)"],
  ["ready", "Taiyaar!"],
];

export default function RecipePage({ id }) {
  const [recipe, setRecipe] = useState(null);
  const [error, setError] = useState("");

  // Poll every 3 s until ready/failed. Each poll also moves the backend job forward.
  // Once ready, refresh when the tab gets focus again (Dadi may have answered on her page).
  const reload = useCallback(() => getRecipe(id).then(setRecipe).catch(() => {}), [id]);
  useEffect(() => {
    window.addEventListener("focus", reload);
    return () => window.removeEventListener("focus", reload);
  }, [reload]);

  useEffect(() => {
    let stop = false;
    let timer;
    async function tick() {
      try {
        const r = await getRecipe(id);
        if (stop) return;
        setRecipe(r);
        setError("");
        if (r.status !== "ready" && r.status !== "failed") timer = setTimeout(tick, 3000);
      } catch (err) {
        if (stop) return;
        setError(err.message);
        if (err.status !== 404) timer = setTimeout(tick, 5000);
      }
    }
    tick();
    return () => { stop = true; clearTimeout(timer); };
  }, [id]);

  if (!recipe) return <div className="card">{error ? <><p className="error" role="alert">{error}</p><a className="button" href="#/">Saari recipes</a></> : <p role="status">Load ho raha hai…</p>}</div>;

  if (recipe.status === "failed") {
    return (
      <div className="card">
        <h2>Kuch gadbad ho gayi</h2>
        <p className="error">{recipe.error || "Processing failed"}</p>
        <a className="button" href="#/">Dobara try karo</a>
      </div>
    );
  }

  if (recipe.status !== "ready") {
    const current = STAGES.findIndex(([s]) => s === recipe.status);
    return (
      <div className="card">
        <h2>{recipe.title}</h2>
        <ol className="stages">
          {STAGES.map(([s, label], i) => (
            <li key={s} className={i < current ? "done" : i === current ? "active" : ""}>{label}</li>
          ))}
        </ol>
        <p className="muted">3 minute ke video mein lagbhag 2–3 minute lagte hain. Tab tak doosri recipes dekho; ye wahan bhi dikhegi.</p>
        <a className="button ghost" href="#/">← Saari recipes</a>
        {error && <p className="error">{error}</p>}
      </div>
    );
  }

  if (!recipe.steps?.length) return (
    <div className="card">
      <h2>Recipe ke steps nahi mile</h2>
      <p className="muted">Recipe dobara kholiye ya naya video chuniye.</p>
      <a className="button" href="#/">Saari recipes</a>
    </div>
  );

  return (
    <>
      <a className="back" href="#/">← Saari recipes</a>
      <CookMode recipe={recipe} onChange={reload} />
    </>
  );
}
