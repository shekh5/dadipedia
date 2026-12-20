import { useEffect, useState } from "react";
import UploadPage from "./components/UploadPage.jsx";
import LibraryPage from "./components/LibraryPage.jsx";
import RecipePage from "./components/RecipePage.jsx";
import DadiPage from "./components/DadiPage.jsx";
import Snow from "./components/Snow.jsx";
import { USE_MOCK } from "./api.js";

// Tiny hash router: "#/" = recipe library, "#/new" = upload, "#/r/<id>" = recipe,
// "#/r/<id>/dadi" = Dadi answers.
// Shareable and works on static hosting.
function useRoute() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const m = hash.match(/^#\/r\/([\w-]+)(\/dadi)?/);
  if (!m) return { page: hash.startsWith("#/new") ? "upload" : "library" };
  return { page: m[2] ? "dadi" : "recipe", id: m[1] };
}

export default function App() {
  const route = useRoute();
  return (
    <div className="app">
      <Snow />
      <header className="topbar">
        <a href="#/" className="brand"><span className="brand-logo">🪔</span><span className="brand-text">Dadipedia</span></a>
        <span className="tagline">Dadi ki recipe, Dadi ki zubaani</span>
        {USE_MOCK && <span className="pill">mock mode</span>}
        <nav className="nav">
          <a href="#/" className={route.page === "library" ? "active" : ""}>📚 Saari recipes</a>
          <a href="#/new" className={`button primary small-btn ${route.page === "upload" ? "active" : ""}`}>➕ Nayi recipe</a>
        </nav>
      </header>
      <main>
        {route.page === "recipe" && <RecipePage key={route.id} id={route.id} />}
        {route.page === "dadi" && <DadiPage key={route.id} id={route.id} />}
        {route.page === "upload" && <UploadPage />}
        {route.page === "library" && <LibraryPage />}
      </main>
      <footer className="footer muted small">❄️ Sardiyon ki recipes, Dadi ki yaadein · Amazon Transcribe + Bedrock (Nova) + S3 + DynamoDB</footer>
    </div>
  );
}
