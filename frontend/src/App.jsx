import { useEffect, useState } from "react";
import UploadPage from "./components/UploadPage.jsx";
import RecipePage from "./components/RecipePage.jsx";
import DadiPage from "./components/DadiPage.jsx";
import Snow from "./components/Snow.jsx";
import { USE_MOCK } from "./api.js";

// Tiny hash router: "#/" = upload, "#/r/<id>" = recipe, "#/r/<id>/dadi" = Dadi answers.
// Shareable and works on static hosting.
function useRoute() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const m = hash.match(/^#\/r\/([\w-]+)(\/dadi)?/);
  if (!m) return { page: "upload" };
  return { page: m[2] ? "dadi" : "recipe", id: m[1] };
}

export default function App() {
  const route = useRoute();
  return (
    <div className="app">
      <Snow />
      <header className="topbar">
        <a href="#/" className="brand">🪔 Dadipedia</a>
        <span className="tagline">Dadi ki recipe, Dadi ki zubaani</span>
        {USE_MOCK && <span className="pill">mock mode</span>}
      </header>
      <main>
        {route.page === "recipe" && <RecipePage key={route.id} id={route.id} />}
        {route.page === "dadi" && <DadiPage key={route.id} id={route.id} />}
        {route.page === "upload" && <UploadPage />}
      </main>
      <footer className="footer muted small">❄️ Sardiyon ki recipes, Dadi ki yaadein · Amazon Transcribe + Bedrock (Nova) + S3 + DynamoDB</footer>
    </div>
  );
}
