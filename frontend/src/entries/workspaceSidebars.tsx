import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BottomWorkbench } from "../features/workspace/BottomWorkbench";
import { LibrarySidebar } from "../features/workspace/LibrarySidebar";
import { PropertiesSidebar } from "../features/workspace/PropertiesSidebar";
import { type LibraryTabId, useWorkspaceStore } from "../features/workspace/workspaceStore";
import "../styles/tokens.css";

function mountSidebars() {
  window.__ECOLENS_SIDEBARS_CTRL__ = {
    sync(snap) {
      useWorkspaceStore.getState().syncSnapshot(snap);
    },
    setLibraryTab(tab: LibraryTabId) {
      useWorkspaceStore.getState().setLibraryTab(tab);
    },
    getLibraryTab() {
      return useWorkspaceStore.getState().libraryTab;
    },
  };

  if (window.__ECOLENS_PENDING_SIDEBARS__) {
    const pending = window.__ECOLENS_PENDING_SIDEBARS__;
    delete window.__ECOLENS_PENDING_SIDEBARS__;
    useWorkspaceStore.getState().syncSnapshot(pending);
  }

  const libHost = document.getElementById("library-panel");
  if (libHost && libHost.dataset.reactMounted !== "1") {
    libHost.dataset.reactMounted = "1";
    createRoot(libHost).render(
      <StrictMode>
        <LibrarySidebar />
      </StrictMode>,
    );
  }

  const propHost = document.getElementById("properties-panel");
  if (propHost && propHost.dataset.reactMounted !== "1") {
    propHost.dataset.reactMounted = "1";
    createRoot(propHost).render(
      <StrictMode>
        <PropertiesSidebar />
      </StrictMode>,
    );
  }

  const workbenchHost = document.getElementById("bottom-workbench-root");
  if (workbenchHost && workbenchHost.dataset.reactMounted !== "1") {
    workbenchHost.dataset.reactMounted = "1";
    createRoot(workbenchHost).render(
      <StrictMode>
        <BottomWorkbench />
      </StrictMode>,
    );
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", mountSidebars, { once: true });
} else {
  mountSidebars();
}
