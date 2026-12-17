import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { DatabasesModal } from "../features/databases/DatabasesModal";
import "../styles/tokens.css";

function mountDatabasesModal() {
  let host = document.getElementById("databases-modal-root");
  if (!host) {
    host = document.createElement("div");
    host.id = "databases-modal-root";
    host.className = "no-print";
    document.body.appendChild(host);
  }
  if (host.dataset.reactMounted === "1") return;
  host.dataset.reactMounted = "1";
  createRoot(host).render(
    <StrictMode>
      <DatabasesModal />
    </StrictMode>,
  );
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", mountDatabasesModal, { once: true });
} else {
  mountDatabasesModal();
}
