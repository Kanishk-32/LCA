import { useEffect } from "react";
import { EdgeGroupInspector, EdgeInspector } from "./EdgeInspector";
import { NodeInspector } from "./NodeInspector";
import { ProjectInspector } from "./ProjectInspector";
import { useWorkspaceStore } from "./workspaceStore";

export function PropertiesSidebar() {
  const diagram = useWorkspaceStore((s) => s.diagram);
  const selection = useWorkspaceStore((s) => s.selection);
  const library = useWorkspaceStore((s) => s.library);

  const selectedNode =
    selection.type === "node" && typeof selection.id === "string"
      ? diagram?.nodes?.find((n) => n.id === selection.id) || null
      : null;

  const selectedEdgeIndex =
    selection.type === "edge" &&
    typeof selection.id === "number" &&
    diagram?.edges?.[selection.id]
      ? selection.id
      : null;

  const groupMatches =
    selection.type === "edge_group" && typeof selection.id === "string" && diagram
      ? (() => {
          const [fromId, toId] = selection.id.split("->");
          return diagram.edges.filter((e) => e.from === fromId && e.to === toId);
        })()
      : [];

  useEffect(() => {
    const titleEl = document.getElementById("properties-title");
    const clearBtn = document.getElementById("btn-clear-selection");
    if (!titleEl || !clearBtn || !diagram) return;

    if (selectedNode) {
      titleEl.textContent = "Step Properties";
      clearBtn.classList.remove("hidden");
    } else if (selectedEdgeIndex !== null) {
      titleEl.textContent = "Flow Properties";
      clearBtn.classList.remove("hidden");
    } else if (groupMatches.length > 0) {
      const allEmissions = groupMatches.every((e) => e.kind === "emission");
      titleEl.textContent = `${allEmissions ? "Emissions" : "Flows"} (${groupMatches.length})`;
      clearBtn.classList.remove("hidden");
    } else {
      titleEl.textContent = "Project Settings";
      clearBtn.classList.add("hidden");
    }
  }, [diagram, selectedNode, selectedEdgeIndex, groupMatches]);

  if (!diagram) return null;

  if (selectedNode) {
    return <NodeInspector key={selectedNode.id} diagram={diagram} node={selectedNode} />;
  }
  if (selectedEdgeIndex !== null) {
    return (
      <EdgeInspector
        key={`edge-${selectedEdgeIndex}-${diagram.edges[selectedEdgeIndex]?.flow || ""}`}
        diagram={diagram}
        edgeIndex={selectedEdgeIndex}
        library={library}
      />
    );
  }
  if (selection.type === "edge_group" && typeof selection.id === "string" && groupMatches.length) {
    return <EdgeGroupInspector key={selection.id} diagram={diagram} groupKey={selection.id} />;
  }

  return <ProjectInspector diagram={diagram} library={library} />;
}
