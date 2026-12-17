import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../styles/tokens.css";
import { AgentDock } from "../features/agent/AgentDock";

const dockEl = document.getElementById("agent-dock");
if (dockEl) {
  createRoot(dockEl).render(
    <StrictMode>
      <AgentDock />
    </StrictMode>
  );
}
