import { useEffect, useState } from "react";
import UploadPage from "./components/UploadPage.jsx";
import RecipePage from "./components/RecipePage.jsx";
import { USE_MOCK } from "./api.js";

// Tiny hash router: "#/" = upload, "#/r/<id>" = recipe. Shareable and works on static hosting.
function useRoute() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const m = hash.match(/^#\/r\/([\w-]+)/);
  return m ? { page: "recipe", id: m[1] } : { page: "upload" };
}

export default function App() {
  const route = useRoute();
  return (
    <div className="app">
      <header className="topbar">
        <a href="#/" className="brand">Dadipedia</a>
        <span className="tagline">Dadi ki recipe, Dadi ki zubaani</span>
        {USE_MOCK && <span className="pill">mock mode</span>}
      </header>
      <main>
        {route.page === "recipe" ? <RecipePage id={route.id} /> : <UploadPage />}
      </main>
    </div>
  );
}
