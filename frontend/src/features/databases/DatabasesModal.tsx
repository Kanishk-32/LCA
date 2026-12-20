import {
  CheckCircle2,
  Database,
  Download,
  ExternalLink,
  Layers,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchAppConfig, requestJson } from "../../api/client";
import type { ProjectDiagram } from "../../api/types";
import { Badge, Button, Modal } from "../../design-system";
import type {
  DatabasesModalOpenOptions,
  DbCatalogEntry,
  DbExchangeRow,
  DbMetaResponse,
  DbMethodMeta,
  DbProcessDetail,
  DbProcessSummary,
  DbSolveResponse,
  DbSourceMeta,
} from "./dbTypes";

type DetailMode = "detail" | "new_process" | "download_manager";
type DetailTab = "io" | "lcia" | "meta";

interface DraftExchangeRow {
  flow_name: string;
  kind: "elementary_out" | "elementary_in" | "tech_input" | "tech_output";
  category: string;
  unit: string;
  amount: string;
}

function fmtNum(val: unknown): string {
  const num = Number(val);
  if (!Number.isFinite(num)) return "0";
  const abs = Math.abs(num);
  if (abs === 0) return "0";
  if (abs >= 1000) return num.toLocaleString(undefined, { maximumFractionDigits: 2 });
  if (abs >= 1) return num.toLocaleString(undefined, { maximumFractionDigits: 3 });
  return num.toPrecision(3);
}

function isSearchableProcessDb(db: DbSourceMeta): boolean {
  return Boolean(db?.indexed && (db.process_count || 0) > 0 && db.format !== "lcia_xlsx");
}

function notifyToast(msg: string) {
  window.__ECOLENS_DATABASES_BRIDGE__?.notifyToast(msg);
}

export function DatabasesModal() {
  const [open, setOpen] = useState(false);
  const [configDefaultMethod, setConfigDefaultMethod] = useState("gwp100_ar6");
  const optionsRef = useRef<DatabasesModalOpenOptions | null>(null);

  useEffect(() => {
    void fetchAppConfig()
      .then((cfg) => {
        if (cfg?.default_method) setConfigDefaultMethod(cfg.default_method);
      })
      .catch(() => {});
  }, []);


  const [databases, setDatabases] = useState<DbSourceMeta[]>([]);
  const [methods, setMethods] = useState<DbMethodMeta[]>([]);
  const [geographies, setGeographies] = useState<string[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [metaError, setMetaError] = useState<string | null>(null);

  const [sourcesOpen, setSourcesOpen] = useState(false);
  const [filterDb, setFilterDb] = useState("");
  const [filterGeo, setFilterGeo] = useState("");
  const [filterCat, setFilterCat] = useState("");
  const [searchQuery, setSearchQuery] = useState("");

  const [items, setItems] = useState<DbProcessSummary[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [searching, setSearching] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);

  const [detailMode, setDetailMode] = useState<DetailMode>("detail");
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<DbProcessDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<DetailTab>("io");
  const [lastSolve, setLastSolve] = useState<DbSolveResponse | null>(null);
  const [solving, setSolving] = useState(false);
  const [importing, setImporting] = useState(false);
  const [calcMethodId, setCalcMethodId] = useState("");
  const [importDepth, setImportDepth] = useState("1");

  // New process builder state (uncontrolled refs so direct DOM .value edits work cleanly)
  const npNameRef = useRef<HTMLInputElement | null>(null);
  const npAmountRef = useRef<HTMLInputElement | null>(null);
  const npUnitRef = useRef<HTMLInputElement | null>(null);
  const npGeoRef = useRef<HTMLInputElement | null>(null);
  const npCatRef = useRef<HTMLInputElement | null>(null);
  const npTechRef = useRef<HTMLInputElement | null>(null);
  const calcAmountRef = useRef<HTMLInputElement | null>(null);
  const [npExchanges, setNpExchanges] = useState<DraftExchangeRow[]>([]);
  const [npSaving, setNpSaving] = useState(false);

  // Download & catalog state
  const [catalog, setCatalog] = useState<DbCatalogEntry[] | null>(null);
  const [catalogErr, setCatalogErr] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [downloadingUrl, setDownloadingUrl] = useState(false);
  const [installingId, setInstallingId] = useState<string | null>(null);

  // Refs for DOM compatibility (tests may set .value + dispatch non-bubbling Event('change'))
  const dbSelectRef = useRef<HTMLSelectElement | null>(null);
  const geoSelectRef = useRef<HTMLSelectElement | null>(null);
  const catSelectRef = useRef<HTMLSelectElement | null>(null);
  const qInputRef = useRef<HTMLInputElement | null>(null);
  const uploadFileRef = useRef<HTMLInputElement | null>(null);
  const downloadUrlRef = useRef<HTMLInputElement | null>(null);

  const searchSeqRef = useRef(0);
  const detailSeqRef = useRef(0);
  const offsetRef = useRef(0);
  const selectedKeyRef = useRef<string | null>(null);
  selectedKeyRef.current = selectedKey;

  const pageSize = Math.max(1, Number(optionsRef.current?.searchLimit) || 60);

  const loadDetail = useCallback(async (dbId: string, processId: string) => {
    const seq = ++detailSeqRef.current;
    setDetailMode("detail");
    setSelectedKey(`${dbId}::${processId}`);
    setLastSolve(null);
    setActiveTab("io");
    setDetailLoading(true);
    setDetailError(null);
    try {
      const loaded = await requestJson<DbProcessDetail>(
        `/api/databases/processes/${encodeURIComponent(dbId)}/${encodeURIComponent(processId)}`,
      );
      if (seq !== detailSeqRef.current) return;
      setSelectedDetail(loaded);
    } catch (err) {
      if (seq !== detailSeqRef.current) return;
      setDetailError(err instanceof Error ? err.message : "Failed to load process");
    } finally {
      if (seq === detailSeqRef.current) setDetailLoading(false);
    }
  }, []);

  const runSearch = useCallback(
    async ({
      q,
      dbId,
      geo,
      cat,
      append = false,
      autoSelectFirst = true,
      resetSelection = false,
    }: {
      q: string;
      dbId: string;
      geo: string;
      cat: string;
      append?: boolean;
      autoSelectFirst?: boolean;
      resetSelection?: boolean;
    }) => {
      const seq = ++searchSeqRef.current;
      const nextOffset = append ? offsetRef.current : 0;
      if (!append) {
        setSearching(true);
        setSearchError(null);
        offsetRef.current = 0;
        setHasMore(false);
        if (resetSelection) {
          selectedKeyRef.current = null;
          setSelectedKey(null);
        }
      } else {
        setLoadingMore(true);
      }
      try {
        const params = new URLSearchParams();
        if (q.trim()) params.set("q", q.trim());
        if (dbId) params.set("db_id", dbId);
        if (geo) params.set("geography", geo);
        if (cat) params.set("category", cat);
        params.set("limit", String(pageSize));
        params.set("offset", String(nextOffset));
        const batch = await requestJson<DbProcessSummary[]>(`/api/databases/processes?${params}`);
        if (seq !== searchSeqRef.current) return;
        setItems((prev) => (append ? [...prev, ...batch] : batch));
        offsetRef.current = nextOffset + batch.length;
        setHasMore(batch.length === pageSize);

        if (!append && autoSelectFirst && !selectedKeyRef.current && batch.length > 0) {
          void loadDetail(batch[0].db_id, batch[0].process_id);
        }
      } catch (err) {
        if (seq !== searchSeqRef.current) return;
        const msg = err instanceof Error ? err.message : "Database search failed";
        if (!append) setSearchError(msg);
        else notifyToast(msg);
      } finally {
        if (seq === searchSeqRef.current) {
          setSearching(false);
          setLoadingMore(false);
        }
      }
    },
    [loadDetail, pageSize],
  );

  const refreshMetaAndSearch = useCallback(
    async ({
      overrideDbId = null,
      selectProcess = null,
    }: {
      overrideDbId?: string | null;
      selectProcess?: { db_id: string; process_id: string } | null;
    } = {}) => {
      setMetaError(null);
      try {
        const meta = await requestJson<DbMetaResponse>("/api/databases");
        const nextDbs = meta.databases || [];
        const nextMethods = meta.methods || [];
        setDatabases(nextDbs);
        setMethods(nextMethods);
        setGeographies(meta.geographies || []);
        setCategories(meta.categories || []);

        const nextDb =
          overrideDbId !== null
            ? overrideDbId
            : nextDbs.some((d) => d.id === filterDb)
              ? filterDb
              : "";
        if (nextDb !== filterDb) setFilterDb(nextDb);

        const nextGeo = (meta.geographies || []).includes(filterGeo) ? filterGeo : "";
        const nextCat = (meta.categories || []).includes(filterCat) ? filterCat : "";

        if (selectProcess) {
          setSelectedKey(`${selectProcess.db_id}::${selectProcess.process_id}`);
        }

        await runSearch({
          q: qInputRef.current?.value ?? searchQuery,
          dbId: nextDb,
          geo: nextGeo,
          cat: nextCat,
          append: false,
          autoSelectFirst: !selectProcess,
        });
        if (selectProcess) {
          await loadDetail(selectProcess.db_id, selectProcess.process_id);
        }
      } catch (err) {
        setMetaError(err instanceof Error ? err.message : "Failed to load databases");
      }
    },
    [filterCat, filterDb, filterGeo, loadDetail, runSearch, searchQuery],
  );

  // Register global controller so #btn-databases & legacy callers open React modal cleanly
  useEffect(() => {
    window.__ECOLENS_DATABASES_CTRL__ = {
      open(opts: DatabasesModalOpenOptions) {
        optionsRef.current = opts;
        setSourcesOpen(false);
        setDetailMode("detail");
        setSelectedKey(null);
        setSelectedDetail(null);
        setLastSolve(null);
        setFilterDb("");
        setFilterGeo("");
        setFilterCat("");
        setSearchQuery("");
        setOpen(true);
      },
      close() {
        setOpen(false);
      },
    };
    return () => {
      delete window.__ECOLENS_DATABASES_CTRL__;
    };
  }, []);

  // Load metadata & initial processes whenever opened
  useEffect(() => {
    if (!open) return;
    void refreshMetaAndSearch({ overrideDbId: "" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  // Listen to native DOM change events on filter selects (non-bubbling Event('change') compatibility)
  useEffect(() => {
    if (!open) return;
    const dbEl = dbSelectRef.current;
    if (!dbEl) return;
    const onNativeDbChange = () => {
      const next = dbEl.value;
      setFilterDb(next);
      void runSearch({
        q: qInputRef.current?.value ?? searchQuery,
        dbId: next,
        geo: geoSelectRef.current?.value ?? filterGeo,
        cat: catSelectRef.current?.value ?? filterCat,
        append: false,
        resetSelection: true,
      });
    };
    dbEl.addEventListener("change", onNativeDbChange);
    return () => dbEl.removeEventListener("change", onNativeDbChange);
  }, [open, filterGeo, filterCat, searchQuery, runSearch]);

  const indexedDbs = useMemo(() => databases.filter((d) => d.indexed), [databases]);
  const searchableDbs = useMemo(() => databases.filter(isSearchableProcessDb), [databases]);
  const pendingCount = useMemo(
    () => databases.filter((d) => !d.indexed).length,
    [databases],
  );
  const totalProcessCount = useMemo(
    () =>
      indexedDbs
        .filter((d) => d.format !== "lcia_xlsx")
        .reduce((acc, d) => acc + (d.process_count || 0), 0),
    [indexedDbs],
  );
  const totalMethodsCount = useMemo(
    () => methods.length || indexedDbs.reduce((acc, d) => acc + (d.method_count || 0), 0),
    [methods, indexedDbs],
  );
  const activeFilteredDb = useMemo(
    () => (filterDb ? indexedDbs.find((d) => d.id === filterDb) : null),
    [filterDb, indexedDbs],
  );

  const defaultMethodObj = useMemo(
    () =>
      methods.find((m) => m.name.toLowerCase() === "ef v3.1") ||
      methods.find((m) => m.name.toLowerCase().includes("ipcc 2021")) ||
      methods[0] ||
      null,
    [methods],
  );
  const activeMethodId = calcMethodId || lastSolve?.lcia_method_id || defaultMethodObj?.id || "";

  const handleSolve = async () => {
    if (!selectedDetail) return;
    const amt = Number(calcAmountRef.current?.value ?? "1");
    if (!Number.isFinite(amt) || amt <= 0) {
      notifyToast("Amount must be greater than zero.");
      return;
    }
    if (!activeMethodId) {
      notifyToast("No LCIA method available to calculate.");
      return;
    }
    setSolving(true);
    try {
      const solve = await requestJson<DbSolveResponse>("/api/databases/calculate", {
        method: "POST",
        body: JSON.stringify({
          db_id: selectedDetail.db_id,
          process_id: selectedDetail.process_id,
          amount: amt,
          lcia_method_id: activeMethodId,
        }),
      });
      setLastSolve(solve);
      setActiveTab("lcia");
      notifyToast(`Solved ${solve.linked_process_count ?? 0} linked processes.`);
    } catch (err) {
      notifyToast(err instanceof Error ? err.message : "Solve failed");
    } finally {
      setSolving(false);
    }
  };

  const handleImportToCanvas = async () => {
    if (!selectedDetail) return;
    const amt = Number(calcAmountRef.current?.value ?? "1");
    if (!Number.isFinite(amt) || amt <= 0) {
      notifyToast("Amount must be greater than zero.");
      return;
    }
    setImporting(true);
    try {
      const diagram = await requestJson<ProjectDiagram>("/api/databases/to-diagram", {
        method: "POST",
        body: JSON.stringify({
          db_id: selectedDetail.db_id,
          process_id: selectedDetail.process_id,
          amount: amt,
          upstream_depth: Number(importDepth) || 1,
          method: optionsRef.current?.fallbackMethod || configDefaultMethod,
        }),
      });
      optionsRef.current?.onImportDiagram(diagram);
      setOpen(false);
    } catch (err) {
      notifyToast(err instanceof Error ? err.message : "Import failed");
    } finally {
      setImporting(false);
    }
  };

  const handleDeleteCustom = async () => {
    if (!selectedDetail) return;
    try {
      await requestJson(
        `/api/databases/processes/${encodeURIComponent(selectedDetail.db_id)}/${encodeURIComponent(selectedDetail.process_id)}`,
        { method: "DELETE" },
      );
      notifyToast(`Deleted "${selectedDetail.name}".`);
      setSelectedKey(null);
      setSelectedDetail(null);
      await refreshMetaAndSearch();
    } catch (err) {
      notifyToast(err instanceof Error ? err.message : "Delete failed");
    }
  };

  const openDownloadManager = async () => {
    setSelectedKey(null);
    setDetailMode("download_manager");
    setCatalogErr(null);
    try {
      const entries = await requestJson<DbCatalogEntry[]>("/api/databases/catalog");
      setCatalog(entries);
    } catch (err) {
      setCatalogErr(err instanceof Error ? err.message : "Failed to load catalog");
    }
  };

  const handleSaveNewProcess = async () => {
    const trimmedName = (npNameRef.current?.value || "").trim();
    const amt = Number(npAmountRef.current?.value ?? "1");
    const unit = (npUnitRef.current?.value || "").trim() || "kg";
    const geography = (npGeoRef.current?.value || "").trim() || "GLO";
    const category = (npCatRef.current?.value || "").trim() || "Custom Processes";
    const technology = (npTechRef.current?.value || "").trim();
    if (!trimmedName) {
      notifyToast("Enter a process name.");
      return;
    }
    if (!Number.isFinite(amt) || amt <= 0) {
      notifyToast("Reference amount must be greater than zero.");
      return;
    }
    const exchanges: Array<Record<string, unknown>> = [];
    for (const r of npExchanges) {
      const fname = r.flow_name.trim();
      const ramt = Number(r.amount);
      if (!fname) continue;
      if (!Number.isFinite(ramt) || ramt <= 0) {
        notifyToast(`Exchange "${fname}" amount must be greater than zero.`);
        return;
      }
      exchanges.push({
        flow_name: fname,
        category: r.category.trim(),
        unit: r.unit.trim() || "kg",
        amount: ramt,
        is_input: r.kind === "tech_input" || r.kind === "elementary_in",
        is_elementary: r.kind === "elementary_out" || r.kind === "elementary_in",
      });
    }
    setNpSaving(true);
    try {
      const created = await requestJson<DbProcessDetail>("/api/databases/processes", {
        method: "POST",
        body: JSON.stringify({
          name: trimmedName,
          geography,
          category,
          unit,
          amount: amt,
          technology,
          exchanges,
        }),
      });
      notifyToast(`Created custom process "${created.name}".`);
      if (npNameRef.current) npNameRef.current.value = "";
      if (npTechRef.current) npTechRef.current.value = "";
      setNpExchanges([]);
      await refreshMetaAndSearch({
        overrideDbId: created.db_id,
        selectProcess: created,
      });
    } catch (err) {
      notifyToast(err instanceof Error ? err.message : "Save failed");
    } finally {
      setNpSaving(false);
    }
  };

  const handleUploadArchive = async () => {
    const file = uploadFileRef.current?.files?.[0];
    if (!file) {
      notifyToast("Select a .zip LCA archive first.");
      return;
    }
    const maxMb = Number(optionsRef.current?.maxUploadMb) || 95;
    if (file.size > maxMb * 1024 * 1024) {
      notifyToast(`File exceeds ${maxMb} MB in-app upload limit.`);
      return;
    }
    setUploading(true);
    try {
      const b64 = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ""));
        reader.onerror = () => reject(new Error("Failed to read local file."));
        reader.readAsDataURL(file);
      });
      const info = await requestJson<DbSourceMeta>("/api/databases/upload", {
        method: "POST",
        body: JSON.stringify({ filename: file.name, content_base64: b64 }),
      });
      notifyToast(
        `Indexed "${info.name}" (${(info.process_count || 0).toLocaleString()} processes).`,
      );
      await refreshMetaAndSearch({
        overrideDbId: (info.process_count || 0) > 0 ? info.id : "",
      });
      setDetailMode("detail");
    } catch (err) {
      notifyToast(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleDownloadUrl = async (overrideUrl?: string, filename?: string, entryId?: string) => {
    const targetUrl = (overrideUrl ?? downloadUrlRef.current?.value ?? "").trim();
    if (!targetUrl) {
      notifyToast("Paste a public https:// .zip URL first.");
      return;
    }
    if (entryId) setInstallingId(entryId);
    else setDownloadingUrl(true);
    try {
      const info = await requestJson<DbSourceMeta>("/api/databases/download-url", {
        method: "POST",
        body: JSON.stringify(filename ? { url: targetUrl, filename } : { url: targetUrl }),
      });
      notifyToast(
        `Installed "${info.name}" (${(info.process_count || 0).toLocaleString()} processes).`,
      );
      await refreshMetaAndSearch({
        overrideDbId: (info.process_count || 0) > 0 ? info.id : "",
      });
      setDetailMode("detail");
    } catch (err) {
      notifyToast(err instanceof Error ? err.message : "Download failed");
    } finally {
      setInstallingId(null);
      setDownloadingUrl(false);
    }
  };

  const techInputs = useMemo(
    () => (selectedDetail?.exchanges || []).filter((e) => e.is_input && !e.is_elementary),
    [selectedDetail],
  );
  const techOutputs = useMemo(
    () => (selectedDetail?.exchanges || []).filter((e) => !e.is_input && !e.is_elementary),
    [selectedDetail],
  );
  const elemFlows = useMemo(
    () => (selectedDetail?.exchanges || []).filter((e) => e.is_elementary),
    [selectedDetail],
  );
  const installedIds = useMemo(
    () => new Set(databases.map((d) => d.id.toLowerCase())),
    [databases],
  );

  const renderExchangeTable = (rows: DbExchangeRow[], emptyMsg: string) => {
    if (!rows.length) {
      return <p className="my-1.5 text-xs text-[var(--text-secondary)]">{emptyMsg}</p>;
    }
    return (
      <div className="db-table-wrap">
        <table className="db-table">
          <thead>
            <tr>
              <th>Flow</th>
              <th>Category</th>
              <th style={{ textAlign: "right" }}>Amount</th>
              <th>Unit</th>
              <th>Provider</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((ex, i) => (
              <tr key={`${ex.flow_name}-${i}`}>
                <td>{ex.flow_name}</td>
                <td style={{ color: "var(--text-secondary)" }}>{ex.category || "—"}</td>
                <td className="mono" style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                  {fmtNum(ex.amount)}
                </td>
                <td className="mono">{ex.unit}</td>
                <td style={{ color: "var(--text-secondary)" }}>{ex.provider_name || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  };

  return (
    <Modal
      open={open}
      onClose={() => setOpen(false)}
      title="Unit Process & LCIA Explorer"
      badge="openLCA Database & Matrix Engine"
      backdropId="databases-modal-backdrop"
      cardClassName="modal-card db-modal-card flex flex-col p-0 overflow-hidden"
      closeButtonId="db-modal-close"
      contentClassName="flex-1 min-h-0 flex flex-col gap-2.5 px-4 py-3 overflow-hidden"
      headerActions={
        <>
          <Button
            id="db-btn-new-process"
            size="sm"
            variant="primary"
            onClick={() => {
              setSelectedKey(null);
              setDetailMode("new_process");
            }}
          >
            <Plus className="h-3.5 w-3.5" />
            <span>New Process</span>
          </Button>
          <Button
            id="db-btn-download-db"
            size="sm"
            variant="secondary"
            onClick={() => void openDownloadManager()}
          >
            <Download className="h-3.5 w-3.5" />
            <span>Download / Upload DB</span>
          </Button>
        </>
      }
    >
      {/* Collapsible Indexed Sources Strip */}
      <div className="db-sources-shell">
        <div className="db-sources-bar">
          <div id="db-sources-summary" className="db-sources-summary">
            {metaError ? (
              <span style={{ color: "var(--err)" }}>Failed to load databases: {metaError}</span>
            ) : !databases.length ? (
              <span>Loading database index...</span>
            ) : (
              <>
                <span>
                  <strong>{indexedDbs.length}</strong> indexed
                </span>
                <span>·</span>
                <span>
                  <strong>{totalProcessCount.toLocaleString()}</strong> processes
                </span>
                <span>·</span>
                <span>
                  <strong>{totalMethodsCount}</strong> LCIA methods
                </span>
                {pendingCount > 0 ? (
                  <>
                    <span>·</span>
                    <span>{pendingCount} .zolca export needed</span>
                  </>
                ) : null}
                {activeFilteredDb ? (
                  <span className="badge" style={{ padding: "2px 8px", fontSize: "0.72rem" }}>
                    Filtered: {activeFilteredDb.name}
                  </span>
                ) : null}
              </>
            )}
          </div>
          <button
            id="db-sources-toggle"
            className="btn btn-sm btn-ghost"
            type="button"
            aria-expanded={sourcesOpen ? "true" : "false"}
            onClick={() => setSourcesOpen((v) => !v)}
          >
            {sourcesOpen ? `Hide sources (${databases.length}) ▴` : `Sources (${databases.length}) ▾`}
          </button>
        </div>

        <div
          id="db-sources-strip"
          className={`db-sources-strip${sourcesOpen ? "" : " hidden"}`}
        >
          {!databases.length ? (
            <span className="db-source-pill is-pending">
              No database archives detected in data/databases or data/packs.
            </span>
          ) : (
            databases.map((db) => {
              const counts: string[] = [];
              if (db.process_count) counts.push(`${db.process_count.toLocaleString()} processes`);
              if (db.method_count) counts.push(`${db.method_count} methods`);
              if (db.category_count) counts.push(`${db.category_count} categories`);
              const badgeText = counts.length ? counts.join(" · ") : db.format;
              const searchable = isSearchableProcessDb(db);
              const activeCls = searchable && filterDb === db.id ? " is-active" : "";
              const inner = (
                <>
                  <span style={{ color: db.indexed ? "var(--ok)" : "var(--warn)", fontWeight: 700 }}>
                    {db.indexed ? "●" : "○"}
                  </span>
                  <strong>{db.name}</strong>
                  <span style={{ color: "var(--text-secondary)" }}>{badgeText}</span>
                </>
              );
              if (searchable) {
                return (
                  <button
                    key={db.id}
                    type="button"
                    className={`db-source-pill${activeCls}`}
                    data-filter-db-id={db.id}
                    title={db.note}
                    onClick={() => {
                      const next = filterDb === db.id ? "" : db.id;
                      setFilterDb(next);
                      void runSearch({
                        q: searchQuery,
                        dbId: next,
                        geo: filterGeo,
                        cat: filterCat,
                        append: false,
                      });
                    }}
                  >
                    {inner}
                  </button>
                );
              }
              return (
                <span key={db.id} className="db-source-pill is-pending" title={db.note}>
                  {inner}
                </span>
              );
            })
          )}
        </div>
      </div>

      {/* Filter & Search Toolbar */}
      <div className="db-toolbar">
        <div className="relative flex items-center" style={{ flex: "1 1 220px", minWidth: 0 }}>
          <Search className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-[var(--text-muted)]" />
          <input
            ref={qInputRef}
            id="db-search-q"
            className="input"
            style={{ paddingLeft: "28px" }}
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                void runSearch({
                  q: searchQuery,
                  dbId: filterDb,
                  geo: filterGeo,
                  cat: filterCat,
                  append: false,
                });
              }
            }}
            placeholder="Search unit processes (e.g., urea, ammonia, electricity, polyethylene)..."
          />
        </div>
        <select
          ref={dbSelectRef}
          id="db-filter-db"
          className="select"
          aria-label="Filter by database"
          value={filterDb}
          onChange={(e) => {
            const next = e.target.value;
            setFilterDb(next);
            void runSearch({
              q: searchQuery,
              dbId: next,
              geo: filterGeo,
              cat: filterCat,
              append: false,
            });
          }}
        >
          <option value="">All databases</option>
          {searchableDbs.map((db) => (
            <option key={db.id} value={db.id}>
              {db.name} ({(db.process_count || 0).toLocaleString()})
            </option>
          ))}
        </select>
        <select
          ref={geoSelectRef}
          id="db-filter-geo"
          className="select"
          aria-label="Filter by geography"
          value={filterGeo}
          onChange={(e) => {
            const next = e.target.value;
            setFilterGeo(next);
            void runSearch({
              q: searchQuery,
              dbId: filterDb,
              geo: next,
              cat: filterCat,
              append: false,
            });
          }}
        >
          <option value="">All geographies</option>
          {geographies.map((g) => (
            <option key={g} value={g}>
              {g}
            </option>
          ))}
        </select>
        <select
          ref={catSelectRef}
          id="db-filter-cat"
          className="select"
          aria-label="Filter by category"
          value={filterCat}
          onChange={(e) => {
            const next = e.target.value;
            setFilterCat(next);
            void runSearch({
              q: searchQuery,
              dbId: filterDb,
              geo: filterGeo,
              cat: next,
              append: false,
            });
          }}
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <button
          id="db-search-btn"
          className="btn btn-sm btn-primary"
          type="button"
          onClick={() =>
            void runSearch({
              q: searchQuery,
              dbId: filterDb,
              geo: filterGeo,
              cat: filterCat,
              append: false,
            })
          }
        >
          Search
        </button>
      </div>

      {/* Main Split Explorer */}
      <div className="db-split" style={{ flex: 1, minHeight: 0 }}>
        {/* Left: Process Results List */}
        <section className="db-list-pane">
          <div className="flex items-center justify-between border-b border-[var(--border)] px-2.5 py-2">
            <span className="panel-title">Unit Processes</span>
            <span id="db-list-count" style={{ fontSize: "0.74rem", color: "var(--text-secondary)" }}>
              {hasMore ? `${items.length}+ shown` : `${items.length} shown`}
            </span>
          </div>
          <div id="db-process-list" className="db-list-scroll">
            {searching ? (
              <div style={{ padding: "14px", color: "var(--text-secondary)", fontSize: "0.84rem" }}>
                Searching...
              </div>
            ) : searchError ? (
              <div style={{ padding: "14px", color: "var(--err)", fontSize: "0.84rem" }}>
                {searchError}
              </div>
            ) : !items.length ? (
              <div style={{ padding: "14px", color: "var(--text-secondary)", fontSize: "0.84rem" }}>
                No matching unit processes found. Try broadening your search or clearing filters.
              </div>
            ) : (
              <>
                {items.map((p) => {
                  const key = `${p.db_id}::${p.process_id}`;
                  const isSel = selectedKey === key;
                  return (
                    <button
                      key={key}
                      type="button"
                      className={`db-proc-row${isSel ? " is-selected" : ""}`}
                      data-db-id={p.db_id}
                      data-proc-id={p.process_id}
                      onClick={() => void loadDetail(p.db_id, p.process_id)}
                    >
                      <div className="flex w-full min-w-0 items-start justify-between gap-1.5">
                        <span
                          className="min-w-0 flex-1 text-[0.84rem] font-semibold leading-snug"
                          style={{ overflowWrap: "anywhere" }}
                        >
                          {p.name}
                        </span>
                        {p.geography ? (
                          <span
                            className="badge shrink-0 truncate"
                            style={{ maxWidth: "110px" }}
                          >
                            {p.geography}
                          </span>
                        ) : null}
                      </div>
                      <div className="flex w-full min-w-0 items-center justify-between gap-2 text-[0.74rem] text-[var(--text-secondary)]">
                        <span
                          className="min-w-0 flex-1 truncate"
                          title={[p.db_id, p.category].filter(Boolean).join(" · ")}
                        >
                          {p.db_id}
                          {p.category ? ` · ${p.category}` : ""}
                        </span>
                        <span className="mono shrink-0 whitespace-nowrap">
                          {fmtNum(p.amount)} {p.unit}
                        </span>
                      </div>
                    </button>
                  );
                })}
                {hasMore ? (
                  <button
                    id="db-load-more"
                    className="btn btn-sm mt-1 w-full"
                    type="button"
                    disabled={loadingMore}
                    onClick={() =>
                      void runSearch({
                        q: searchQuery,
                        dbId: filterDb,
                        geo: filterGeo,
                        cat: filterCat,
                        append: true,
                      })
                    }
                  >
                    {loadingMore ? "Loading..." : `Load next ${pageSize} processes`}
                  </button>
                ) : null}
              </>
            )}
          </div>
        </section>

        {/* Right: Process Inspector / New Process Builder / Download Manager */}
        <section className="db-detail-pane" id="db-detail-pane">
          {detailMode === "new_process" ? (
            <>
              <div className="db-detail-header flex flex-wrap items-center justify-between gap-2.5">
                <div>
                  <span className="badge">Create Custom Unit Process</span>
                  <h3 className="m-0 mt-1 text-base font-semibold">Add New Process to Explorer</h3>
                </div>
                <Button
                  id="db-new-proc-save"
                  size="sm"
                  variant="primary"
                  disabled={npSaving}
                  onClick={() => void handleSaveNewProcess()}
                >
                  {npSaving ? "Saving..." : "Save Process"}
                </Button>
              </div>
              <div className="db-detail-scroll">
                <div className="db-form-card">
                  <div className="db-form-grid">
                    <div style={{ gridColumn: "span 2" }}>
                      <label className="db-field-label" htmlFor="db-np-name">
                        Process Name *
                      </label>
                      <input
                        ref={npNameRef}
                        id="db-np-name"
                        className="input"
                        type="text"
                        defaultValue=""
                        placeholder="e.g., Recycled Aluminum Rolling (Custom)"
                      />
                    </div>
                    <div>
                      <label className="db-field-label" htmlFor="db-np-amount">
                        Ref. Amount *
                      </label>
                      <input
                        ref={npAmountRef}
                        id="db-np-amount"
                        className="input mono"
                        type="number"
                        step="any"
                        min="0.0001"
                        defaultValue="1"
                      />
                    </div>
                    <div>
                      <label className="db-field-label" htmlFor="db-np-unit">
                        Ref. Unit *
                      </label>
                      <input
                        ref={npUnitRef}
                        id="db-np-unit"
                        className="input mono"
                        type="text"
                        defaultValue="kg"
                        placeholder="kg, kWh, MJ, m2..."
                      />
                    </div>
                    <div>
                      <label className="db-field-label" htmlFor="db-np-geo">
                        Geography
                      </label>
                      <input
                        ref={npGeoRef}
                        id="db-np-geo"
                        className="input"
                        type="text"
                        defaultValue="GLO"
                      />
                    </div>
                    <div>
                      <label className="db-field-label" htmlFor="db-np-cat">
                        Category
                      </label>
                      <input
                        ref={npCatRef}
                        id="db-np-cat"
                        className="input"
                        type="text"
                        defaultValue="Custom Processes"
                      />
                    </div>
                    <div style={{ gridColumn: "1 / -1" }}>
                      <label className="db-field-label" htmlFor="db-np-tech">
                        Technology / Documentation Notes
                      </label>
                      <input
                        ref={npTechRef}
                        id="db-np-tech"
                        className="input"
                        type="text"
                        defaultValue=""
                        placeholder="Optional process boundary, data source, or notes"
                      />
                    </div>
                  </div>
                </div>

                <div className="db-form-card">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                    <span className="panel-title">Inputs &amp; Elementary Exchanges</span>
                    <div className="flex flex-wrap gap-1.5">
                      {[
                        ["+ CO₂ fossil", "Carbon dioxide, fossil", "elementary_out", "Elementary flows/emission/air", "kg", "1"],
                        ["+ CH₄", "Methane, fossil", "elementary_out", "Elementary flows/emission/air", "kg", "0.01"],
                        ["+ Electricity", "Electricity, medium voltage", "tech_input", "Energy", "kWh", "0.5"],
                      ].map(([label, flow_name, kind, category, unit, amount]) => (
                        <button
                          key={label}
                          type="button"
                          className="btn btn-sm btn-ghost"
                          onClick={() =>
                            setNpExchanges((prev) => [
                              ...prev,
                              {
                                flow_name,
                                kind: kind as DraftExchangeRow["kind"],
                                category,
                                unit,
                                amount,
                              },
                            ])
                          }
                        >
                          {label}
                        </button>
                      ))}
                      <button
                        type="button"
                        id="db-np-add-row"
                        className="btn btn-sm"
                        onClick={() =>
                          setNpExchanges((prev) => [
                            ...prev,
                            {
                              flow_name: "",
                              kind: "tech_input",
                              category: "Materials",
                              unit: "kg",
                              amount: "1",
                            },
                          ])
                        }
                      >
                        + Blank Row
                      </button>
                    </div>
                  </div>

                  {!npExchanges.length ? (
                    <p className="my-1 text-xs text-[var(--text-secondary)]">
                      No exchanges added yet. Use the quick-add presets or &quot;+ Blank Row&quot; above.
                    </p>
                  ) : (
                    <div className="grid gap-1.5">
                      {npExchanges.map((r, idx) => (
                        <div key={idx} className="db-exchange-edit-row">
                          <input
                            className="input input-sm"
                            value={r.flow_name}
                            placeholder="Flow name"
                            onChange={(e) =>
                              setNpExchanges((prev) =>
                                prev.map((row, i) => (i === idx ? { ...row, flow_name: e.target.value } : row)),
                              )
                            }
                          />
                          <select
                            className="select"
                            style={{ height: "30px", padding: "2px 6px", fontSize: "0.76rem" }}
                            value={r.kind}
                            onChange={(e) => {
                              const nextKind = e.target.value as DraftExchangeRow["kind"];
                              setNpExchanges((prev) =>
                                prev.map((row, i) =>
                                  i === idx
                                    ? {
                                        ...row,
                                        kind: nextKind,
                                        category:
                                          row.category ||
                                          (nextKind === "elementary_out"
                                            ? "Elementary flows/emission/air"
                                            : nextKind === "elementary_in"
                                              ? "Elementary flows/resource"
                                              : row.category),
                                      }
                                    : row,
                                ),
                              );
                            }}
                          >
                            <option value="elementary_out">Emission (elem)</option>
                            <option value="elementary_in">Resource (elem)</option>
                            <option value="tech_input">Input (tech)</option>
                            <option value="tech_output">Co-product (out)</option>
                          </select>
                          <input
                            className="input input-sm"
                            value={r.category}
                            placeholder="Compartment"
                            onChange={(e) =>
                              setNpExchanges((prev) =>
                                prev.map((row, i) => (i === idx ? { ...row, category: e.target.value } : row)),
                              )
                            }
                          />
                          <input
                            className="input input-sm mono"
                            type="number"
                            step="any"
                            min="0.000001"
                            value={r.amount}
                            onChange={(e) =>
                              setNpExchanges((prev) =>
                                prev.map((row, i) => (i === idx ? { ...row, amount: e.target.value } : row)),
                              )
                            }
                          />
                          <input
                            className="input input-sm mono"
                            value={r.unit}
                            placeholder="kg"
                            onChange={(e) =>
                              setNpExchanges((prev) =>
                                prev.map((row, i) => (i === idx ? { ...row, unit: e.target.value } : row)),
                              )
                            }
                          />
                          <button
                            type="button"
                            className="btn btn-sm btn-ghost"
                            title="Remove flow"
                            onClick={() => setNpExchanges((prev) => prev.filter((_, i) => i !== idx))}
                          >
                            ✕
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </>
          ) : detailMode === "download_manager" ? (
            <>
              <div className="db-detail-header">
                <span className="badge">Database Downloader &amp; Importer</span>
                <h3 className="m-0 mt-1 text-base font-semibold">
                  Download or Upload Open LCA Databases (.zip)
                </h3>
              </div>
              <div className="db-detail-scroll space-y-3">
                <div className="db-form-card">
                  <div className="panel-title mb-1.5">1. Upload Local Database Archive (.zip)</div>
                  <p className="m-0 mb-2.5 text-xs text-[var(--text-secondary)]">
                    Import any openLCA JSON-LD (1.x or 2.x) or EcoSpold v1 <code>.zip</code> archive
                    directly into EcoLens without replacing existing libraries.
                  </p>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      ref={uploadFileRef}
                      id="db-upload-file"
                      type="file"
                      accept=".zip,application/zip"
                      className="input"
                      style={{ maxWidth: "360px", padding: "4px 8px" }}
                    />
                    <Button
                      id="db-upload-submit"
                      size="sm"
                      variant="primary"
                      disabled={uploading}
                      onClick={() => void handleUploadArchive()}
                    >
                      <Upload className="h-3.5 w-3.5" />
                      <span>{uploading ? "Indexing..." : "Upload & Index"}</span>
                    </Button>
                  </div>
                </div>

                <div className="db-form-card">
                  <div className="panel-title mb-1.5">
                    2. Download Direct HTTPS JSON-LD / EcoSpold .zip URL
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      ref={downloadUrlRef}
                      id="db-download-url-input"
                      type="url"
                      className="input"
                      style={{ flex: "1 1 280px" }}
                      placeholder="https://.../openlca-json-ld-export.zip"
                    />
                    <Button
                      id="db-download-url-btn"
                      size="sm"
                      variant="primary"
                      disabled={downloadingUrl}
                      onClick={() => void handleDownloadUrl()}
                    >
                      {downloadingUrl ? "Downloading..." : "Download & Index"}
                    </Button>
                  </div>
                </div>

                <div className="db-form-card">
                  <div className="panel-title mb-2">3. Public Open-Access LCI Repositories</div>
                  <div id="db-catalog-list" className="text-xs text-[var(--text-secondary)]">
                    {catalogErr ? (
                      <span style={{ color: "var(--err)" }}>Failed to load catalog: {catalogErr}</span>
                    ) : catalog === null ? (
                      "Loading public catalog..."
                    ) : (
                      catalog.map((entry) => {
                        const installed = installedIds.has(entry.id.toLowerCase());
                        return (
                          <div key={entry.id} className="db-catalog-row">
                            <div className="min-w-0 flex-1 basis-[260px]">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <strong className="text-[var(--text-primary)]">{entry.name}</strong>
                                <span className="badge">{entry.region}</span>
                                <span className="text-[11px] text-[var(--text-secondary)]">
                                  {entry.processes_hint}
                                </span>
                              </div>
                              <div className="mt-0.5 text-xs text-[var(--text-secondary)]">
                                {entry.description}
                              </div>
                            </div>
                            <div className="shrink-0">
                              {installed ? (
                                <Badge tone="emerald">
                                  <CheckCircle2 className="h-3 w-3" />
                                  Installed
                                </Badge>
                              ) : entry.direct_zip ? (
                                <Button
                                  size="sm"
                                  variant="primary"
                                  disabled={installingId === entry.id}
                                  onClick={() =>
                                    void handleDownloadUrl(entry.url, `${entry.id}.zip`, entry.id)
                                  }
                                >
                                  {installingId === entry.id ? "Installing..." : "Download & Install"}
                                </Button>
                              ) : (
                                <a
                                  href={entry.url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="btn btn-sm inline-flex items-center gap-1"
                                >
                                  <span>Open Portal</span>
                                  <ExternalLink className="h-3 w-3" />
                                </a>
                              )}
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>
              </div>
            </>
          ) : detailLoading ? (
            <div className="db-detail-scroll">
              <div className="p-4 text-sm text-[var(--text-secondary)]">
                Loading process exchanges...
              </div>
            </div>
          ) : detailError ? (
            <div className="db-detail-scroll">
              <div className="p-4 text-sm" style={{ color: "var(--err)" }}>
                {detailError}
              </div>
            </div>
          ) : !selectedDetail ? (
            <div className="db-detail-scroll">
              <div className="p-5 text-sm text-[var(--text-secondary)]">
                <Database className="mb-2 h-5 w-5 text-[var(--accent)]" />
                Select a unit process on the left to inspect its exchanges, pre-computed benchmarks,
                solve its full upstream product system (<code>s = A⁻¹f</code>), or import it onto the
                flow canvas.
              </div>
            </div>
          ) : (
            <>
              <div className="db-detail-header">
                <div className="flex flex-wrap items-start justify-between gap-2.5">
                  <div className="min-w-0 flex-1 basis-[260px]">
                    <div className="text-xs text-[var(--text-secondary)]">
                      {[selectedDetail.category, selectedDetail.sub_category]
                        .filter(Boolean)
                        .join(" / ") || "Unit Process"}
                    </div>
                    <h3 className="m-0 my-1 break-words text-base font-semibold leading-snug">
                      {selectedDetail.name}
                    </h3>
                    <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--text-secondary)]">
                      <span className="badge">{selectedDetail.db_id}</span>
                      <span className="badge">{selectedDetail.geography || "GLO"}</span>
                      <span className="mono">
                        Ref: {fmtNum(selectedDetail.amount)} {selectedDetail.unit}
                      </span>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <input
                      key={`${selectedDetail.db_id}::${selectedDetail.process_id}`}
                      ref={calcAmountRef}
                      id="db-calc-amount"
                      className="input mono"
                      type="number"
                      step="any"
                      min="0.0001"
                      defaultValue="1"
                      style={{ width: "76px", height: "30px", padding: "4px 8px" }}
                      title="Functional unit amount"
                    />
                    <span className="mono text-xs">{selectedDetail.unit}</span>
                    <select
                      id="db-calc-method"
                      className="select"
                      aria-label="LCIA Method"
                      value={activeMethodId}
                      onChange={(e) => setCalcMethodId(e.target.value)}
                      style={{
                        width: "auto",
                        maxWidth: "210px",
                        height: "30px",
                        padding: "2px 8px",
                        fontSize: "0.78rem",
                      }}
                    >
                      {methods.length ? (
                        methods.map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.name} ({m.categories?.length || 0} cats)
                          </option>
                        ))
                      ) : (
                        <option value="">No LCIA methods indexed</option>
                      )}
                    </select>
                    <Button
                      id="db-btn-solve"
                      size="sm"
                      variant="primary"
                      disabled={solving}
                      onClick={() => void handleSolve()}
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      <span>{solving ? "Solving matrix..." : "Solve Product System"}</span>
                    </Button>
                    <select
                      id="db-import-depth"
                      className="select"
                      title="Upstream tiers to expand on canvas"
                      value={importDepth}
                      onChange={(e) => setImportDepth(e.target.value)}
                      style={{
                        width: "auto",
                        height: "30px",
                        padding: "2px 6px",
                        fontSize: "0.76rem",
                      }}
                    >
                      <option value="1">Canvas: 1 tier</option>
                      <option value="2">Canvas: 2 tiers</option>
                    </select>
                    <Button
                      id="db-btn-import"
                      size="sm"
                      variant="secondary"
                      disabled={importing}
                      onClick={() => void handleImportToCanvas()}
                      title="Convert this process & upstream inputs into editable canvas nodes"
                    >
                      <Layers className="h-3.5 w-3.5" />
                      <span>{importing ? "Importing..." : "+ Import to Canvas"}</span>
                    </Button>
                    {selectedDetail.db_id === "custom_processes" ||
                    String(selectedDetail.process_id).startsWith("custom_") ? (
                      <Button
                        id="db-btn-delete-custom"
                        size="sm"
                        variant="ghost"
                        onClick={() => void handleDeleteCustom()}
                        style={{ color: "var(--err)" }}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        <span>Delete</span>
                      </Button>
                    ) : null}
                  </div>
                </div>
              </div>

              <div className="db-tabs">
                <button
                  type="button"
                  className={`btn btn-sm ${activeTab === "io" ? "btn-primary" : "btn-ghost"}`}
                  onClick={() => setActiveTab("io")}
                >
                  Inputs &amp; Outputs
                </button>
                <button
                  type="button"
                  className={`btn btn-sm ${activeTab === "lcia" ? "btn-primary" : "btn-ghost"}`}
                  onClick={() => setActiveTab("lcia")}
                >
                  LCIA Results{lastSolve ? " ●" : ""}
                </button>
                <button
                  type="button"
                  className={`btn btn-sm ${activeTab === "meta" ? "btn-primary" : "btn-ghost"}`}
                  onClick={() => setActiveTab("meta")}
                >
                  Benchmarks &amp; Notes
                </button>
              </div>

              <div className="db-detail-scroll">
                {activeTab === "io" ? (
                  <>
                    <h4 className="my-1 text-xs font-semibold">
                      Outputs / Reference Product ({techOutputs.length})
                    </h4>
                    {renderExchangeTable(techOutputs, "No technosphere output exchanges recorded.")}
                    <h4 className="my-2 text-xs font-semibold">
                      Technosphere Inputs ({techInputs.length})
                    </h4>
                    {renderExchangeTable(techInputs, "No technosphere inputs recorded.")}
                    <h4 className="my-2 text-xs font-semibold">
                      Direct Elementary Flows ({elemFlows.length})
                    </h4>
                    {renderExchangeTable(elemFlows, "No direct elementary flows recorded.")}
                  </>
                ) : activeTab === "lcia" ? (
                  !lastSolve ? (
                    <p className="text-xs text-[var(--text-secondary)]">
                      Click <strong>Solve Product System</strong> above to run recursive matrix
                      linking (<code>s = A⁻¹f</code>, <code>g = Bs</code>, <code>h = Cg</code>)
                      across the database.
                    </p>
                  ) : (
                    (() => {
                      const primaryScore =
                        lastSolve.category_scores?.find(
                          (c) => c.category_name === lastSolve.primary_category,
                        ) || lastSolve.category_scores?.[0];
                      return (
                        <div className="space-y-3">
                          <div className="db-summary-cards">
                            <div className="db-stat-card">
                              <div className="text-xs text-[var(--text-secondary)]">
                                {lastSolve.primary_category || "Primary Impact"}
                              </div>
                              <div className="mono mt-0.5 text-base font-bold">
                                {primaryScore
                                  ? `${fmtNum(primaryScore.total_impact)} ${primaryScore.unit}`
                                  : "—"}
                              </div>
                              {primaryScore?.benchmark_impact != null ? (
                                <div className="mt-0.5 text-xs text-[var(--text-secondary)]">
                                  BAFU Benchmark: {fmtNum(primaryScore.benchmark_impact)}{" "}
                                  {primaryScore.unit}
                                </div>
                              ) : null}
                            </div>
                            <div className="db-stat-card">
                              <div className="text-xs text-[var(--text-secondary)]">
                                Linked Supply Chain Processes
                              </div>
                              <div className="mono mt-0.5 text-base font-bold">
                                {Number(lastSolve.linked_process_count ?? 0).toLocaleString()}
                              </div>
                              <div className="mt-0.5 text-xs text-[var(--text-secondary)]">
                                Matrix residual: {Number(lastSolve.residual_error ?? 0).toExponential(2)}
                              </div>
                            </div>
                            <div className="db-stat-card">
                              <div className="text-xs text-[var(--text-secondary)]">
                                Method &amp; Functional Unit
                              </div>
                              <div className="mt-0.5 text-xs font-semibold">
                                {lastSolve.lcia_method_name}
                              </div>
                              <div className="mono mt-0.5 text-xs text-[var(--text-secondary)]">
                                {fmtNum(lastSolve.functional_unit_amount)} {lastSolve.functional_unit}
                              </div>
                            </div>
                          </div>

                          {lastSolve.warnings?.map((w, idx) => (
                            <div
                              key={idx}
                              className="rounded-md px-2.5 py-1.5 text-xs"
                              style={{
                                color: "var(--warn)",
                                border: "1px solid rgba(245,158,11,0.35)",
                                background: "rgba(245,158,11,0.08)",
                              }}
                            >
                              ⚠ {w}
                            </div>
                          ))}

                          <h4 className="m-0 text-xs font-semibold">
                            Impact Categories ({lastSolve.category_scores.length})
                          </h4>
                          <div className="db-table-wrap">
                            <table className="db-table">
                              <thead>
                                <tr>
                                  <th>Category</th>
                                  <th style={{ textAlign: "right" }}>Calculated</th>
                                  <th>Unit</th>
                                  <th style={{ textAlign: "right" }}>BAFU Benchmark</th>
                                </tr>
                              </thead>
                              <tbody>
                                {lastSolve.category_scores.map((c) => (
                                  <tr key={c.category_name}>
                                    <td
                                      style={{
                                        fontWeight:
                                          c.category_name === lastSolve.primary_category ? 700 : 500,
                                      }}
                                    >
                                      {c.category_name}
                                    </td>
                                    <td className="mono" style={{ textAlign: "right" }}>
                                      {fmtNum(c.total_impact)}
                                    </td>
                                    <td className="mono">{c.unit}</td>
                                    <td
                                      className="mono"
                                      style={{ textAlign: "right", color: "var(--text-secondary)" }}
                                    >
                                      {c.benchmark_impact != null ? fmtNum(c.benchmark_impact) : "—"}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>

                          <h4 className="m-0 text-xs font-semibold">
                            Top Upstream Process Contributors
                          </h4>
                          <div className="db-table-wrap">
                            <table className="db-table">
                              <thead>
                                <tr>
                                  <th>Process</th>
                                  <th>Geo</th>
                                  <th style={{ textAlign: "right" }}>Scaling</th>
                                  <th style={{ textAlign: "right" }}>Impact</th>
                                  <th style={{ textAlign: "right" }}>Share</th>
                                </tr>
                              </thead>
                              <tbody>
                                {(lastSolve.top_processes || []).map((tp, idx) => (
                                  <tr key={`${tp.name}-${idx}`}>
                                    <td>{tp.name}</td>
                                    <td>{tp.geography || "—"}</td>
                                    <td className="mono" style={{ textAlign: "right" }}>
                                      {fmtNum(tp.scaling_factor)} {tp.unit}
                                    </td>
                                    <td className="mono" style={{ textAlign: "right" }}>
                                      {fmtNum(tp.impact)}
                                    </td>
                                    <td className="mono" style={{ textAlign: "right" }}>
                                      {Number(tp.share_pct ?? 0).toFixed(1)}%
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>

                          <h4 className="m-0 text-xs font-semibold">
                            Top Contributing Elementary Flows
                          </h4>
                          <div className="db-table-wrap">
                            <table className="db-table">
                              <thead>
                                <tr>
                                  <th>Elementary Flow</th>
                                  <th>Compartment</th>
                                  <th style={{ textAlign: "right" }}>Inventory Amount</th>
                                  <th style={{ textAlign: "right" }}>Impact</th>
                                </tr>
                              </thead>
                              <tbody>
                                {(lastSolve.top_elementary_flows || []).map((ef, idx) => (
                                  <tr key={`${ef.flow_name}-${idx}`}>
                                    <td>{ef.flow_name}</td>
                                    <td style={{ color: "var(--text-secondary)" }}>
                                      {ef.compartment || "—"}
                                    </td>
                                    <td className="mono" style={{ textAlign: "right" }}>
                                      {fmtNum(ef.amount)} {ef.unit}
                                    </td>
                                    <td className="mono" style={{ textAlign: "right" }}>
                                      {fmtNum(ef.impact)}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </div>
                      );
                    })()
                  )
                ) : (
                  <div className="space-y-2 text-xs">
                    <div>
                      <strong>Geography:</strong> {selectedDetail.geography || "—"} ·{" "}
                      <strong>Time period:</strong> {selectedDetail.time_period || "—"}
                    </div>
                    {selectedDetail.technology ? (
                      <div>
                        <strong>Technology:</strong> {selectedDetail.technology}
                      </div>
                    ) : null}
                    {selectedDetail.included_processes ? (
                      <div>
                        <strong>Included processes:</strong> {selectedDetail.included_processes}
                      </div>
                    ) : null}
                    {selectedDetail.general_comment ? (
                      <div>
                        <strong>Comment:</strong> {selectedDetail.general_comment}
                      </div>
                    ) : null}
                    <h4 className="pt-2 text-xs font-semibold">
                      Pre-Computed Database Benchmarks (
                      {Object.entries(selectedDetail.benchmarks || {}).length})
                    </h4>
                    {Object.entries(selectedDetail.benchmarks || {}).length ? (
                      <div className="db-table-wrap">
                        <table className="db-table">
                          <thead>
                            <tr>
                              <th>Metric</th>
                              <th style={{ textAlign: "right" }}>Value</th>
                            </tr>
                          </thead>
                          <tbody>
                            {Object.entries(selectedDetail.benchmarks || {}).map(([k, v]) => (
                              <tr key={k}>
                                <td>{k}</td>
                                <td className="mono" style={{ textAlign: "right" }}>
                                  {fmtNum(v)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <p className="text-xs text-[var(--text-secondary)]">
                        No external benchmark row matched this process/geography.
                      </p>
                    )}
                  </div>
                )}
              </div>
            </>
          )}
        </section>
      </div>
    </Modal>
  );
}
