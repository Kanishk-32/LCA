import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { LandingPage } from "../features/landing/LandingPage";
import "../styles/tokens.css";

const rootEl = document.getElementById("root");
if (rootEl) {
  createRoot(rootEl).render(
    <StrictMode>
      <LandingPage />
    </StrictMode>,
  );
}
