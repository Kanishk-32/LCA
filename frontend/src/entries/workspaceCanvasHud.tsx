import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { CanvasHud } from "../features/canvas/CanvasHud";
import "../styles/tokens.css";

function mountCanvasHud() {
  const host = document.getElementById("canvas-hud-root");
  if (!host || host.dataset.reactMounted === "1") return;
  host.dataset.reactMounted = "1";
  createRoot(host).render(
    <StrictMode>
      <CanvasHud />
    </StrictMode>,
  );
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", mountCanvasHud, { once: true });
} else {
  mountCanvasHud();
}
