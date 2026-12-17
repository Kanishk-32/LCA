import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../styles/tokens.css";
import { ExamplesPage } from "../features/pages/ExamplesPage";

const rootEl = document.getElementById("root");
if (rootEl) {
  createRoot(rootEl).render(
    <StrictMode>
      <ExamplesPage />
    </StrictMode>,
  );
}
