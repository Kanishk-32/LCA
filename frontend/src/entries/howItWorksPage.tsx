import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../styles/tokens.css";
import { HowItWorksPage } from "../features/pages/HowItWorksPage";

const rootEl = document.getElementById("root");
if (rootEl) {
  createRoot(rootEl).render(
    <StrictMode>
      <HowItWorksPage />
    </StrictMode>,
  );
}
