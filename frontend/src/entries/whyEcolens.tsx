import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../styles/tokens.css";
import { WhyEcoLensPage } from "../features/comparison/WhyEcoLensPage";

const rootEl = document.getElementById("root");
if (rootEl) {
  createRoot(rootEl).render(
    <StrictMode>
      <WhyEcoLensPage />
    </StrictMode>
  );
}
