import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { ResultsOverlay } from "../features/results/ResultsOverlay";
import "../styles/tokens.css";

function mountWorkspaceResults() {
  const host = document.getElementById("results-overlay");
  if (!host || host.dataset.reactMounted === "1") return;
  host.dataset.reactMounted = "1";
  createRoot(host).render(
    <StrictMode>
      <ResultsOverlay />
    </StrictMode>,
  );
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", mountWorkspaceResults, { once: true });
} else {
  mountWorkspaceResults();
}
