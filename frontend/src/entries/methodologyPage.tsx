import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../styles/tokens.css";
import { MethodologyPage } from "../features/pages/MethodologyPage";

const rootEl = document.getElementById("root");
if (rootEl) {
  createRoot(rootEl).render(
    <StrictMode>
      <MethodologyPage />
    </StrictMode>,
  );
}
