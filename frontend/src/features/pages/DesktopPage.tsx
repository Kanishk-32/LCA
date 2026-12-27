import { ArrowRight, CheckCircle2, Download, ShieldAlert } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";
import { fetchAppConfig } from "../../api/client";
import type { AppConfig } from "../../api/types";
import { PageHero } from "../../components/site/PageHero";
import { SiteFooter } from "../../components/site/SiteFooter";
import { revealProps } from "../../components/site/motion";
import { Badge, Button, Card } from "../../design-system";

export function DesktopPage() {
  const reduced = Boolean(useReducedMotion());
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [osTab, setOsTab] = useState<"mac" | "win">("mac");

  useEffect(() => {
    const ua = `${navigator.userAgent || ""} ${navigator.platform || ""}`;
    setOsTab(/Windows|Win32|Win64|WOW64/i.test(ua) ? "win" : "mac");
    void fetchAppConfig().then(setConfig).catch(() => {});
  }, []);

  const dmgUrl = config?.desktop_dmg_url;
  const winUrl = config?.desktop_win_url;
  const dmgFilename = config?.desktop_dmg_filename || "EcoLens-arm64.dmg";
  const winFilename = config?.desktop_win_filename || "EcoLens-win-x64.exe";

  return (
    <div className="min-h-[100svh] bg-[var(--bg-app)] text-[var(--text-primary)] font-[var(--font-sans)] overflow-x-clip">
      <PageHero
        active="resources"
        eyebrow="Standalone Desktop Runtime"
        title="Install EcoLens natively on macOS & Windows."
        description="Run the complete React + Python Leontief solver locally without browser tab memory caps, keeping full multi-gigabyte EcoSpold v1 and openLCA database archives stored on your own disk."
        imageSrc="/assets/canopy-lab.jpg"
        imageAlt="Desktop laboratory runtime environment"
        actions={
          <a href="/app.html">
            <Button variant="secondary" size="lg">
              <span>Or Launch Web Workspace Now</span>
              <ArrowRight className="h-4 w-4" />
            </Button>
          </a>
        }
      />

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20 space-y-8">
        <motion.div {...revealProps(reduced)} className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-7 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Badge tone="emerald">Desktop Installers</Badge>
              <span className="font-mono text-xs text-[var(--text-muted)]">
                macOS arm64 &amp; Windows x64
              </span>
            </div>

            <div className="flex flex-wrap gap-3">
              {dmgUrl ? (
                <a id="btn-download-dmg" href={dmgUrl} target="_blank" rel="noopener noreferrer">
                  <Button variant="lime" size="lg">
                    <Download className="h-4 w-4" />
                    <span>Download for macOS (.dmg)</span>
                  </Button>
                </a>
              ) : (
                <Button id="btn-download-dmg" variant="lime" size="lg" disabled>
                  <Download className="h-4 w-4" />
                  <span>macOS (.dmg) Build Loading...</span>
                </Button>
              )}

              {winUrl ? (
                <a id="btn-download-win" href={winUrl} target="_blank" rel="noopener noreferrer">
                  <Button variant="secondary" size="lg">
                    <Download className="h-4 w-4" />
                    <span>Download for Windows (.exe)</span>
                  </Button>
                </a>
              ) : (
                <Button id="btn-download-win" variant="secondary" size="lg" disabled>
                  <Download className="h-4 w-4" />
                  <span>Windows (.exe) Pending Release</span>
                </Button>
              )}
            </div>

            <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)] p-4">
              <div className="flex items-start gap-2.5 text-xs">
                <ShieldAlert className="h-4 w-4 text-[var(--energy)] shrink-0 mt-0.5" />
                <div className="space-y-1 text-[var(--text-secondary)]">
                  <div className="font-semibold text-[var(--text-primary)]">
                    Unsigned Open-Source Installers &amp; SHA-256 Checksums
                  </div>
                  <p>
                    EcoLens installers do not yet carry commercial Apple Developer Notarization or
                    Microsoft Authenticode certificates. Verify the published{" "}
                    <code className="font-mono">SHA256SUMS</code> file on GitHub Releases before
                    allowing execution in macOS Gatekeeper or Windows SmartScreen.
                  </p>
                </div>
              </div>
            </div>
          </Card>

          <Card className="lg:col-span-5 space-y-4">
            <div className="flex gap-2 border-b border-[var(--border)] pb-3">
              <button
                type="button"
                id="tab-install-mac"
                onClick={() => setOsTab("mac")}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                  osTab === "mac"
                    ? "bg-[var(--accent)] text-[var(--accent-contrast)] font-semibold"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                macOS Setup
              </button>
              <button
                type="button"
                id="tab-install-win"
                onClick={() => setOsTab("win")}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] ${
                  osTab === "win"
                    ? "bg-[var(--accent)] text-[var(--accent-contrast)] font-semibold"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                Windows Setup
              </button>
            </div>

            {osTab === "mac" ? (
              <ol id="install-steps-mac" className="space-y-2 text-xs text-[var(--text-secondary)] pl-4 m-0">
                <li>Download <code className="font-mono">{dmgFilename}</code>.</li>
                <li>Compare SHA-256 hash using <code className="font-mono">shasum -a 256</code> against GitHub Release checksums.</li>
                <li>Drag <strong>EcoLens.app</strong> to Applications; if Gatekeeper warns, approve in <em>System Settings → Privacy &amp; Security → Open Anyway</em>.</li>
              </ol>
            ) : (
              <ol id="install-steps-win" className="space-y-2 text-xs text-[var(--text-secondary)] pl-4 m-0">
                <li>Download <code className="font-mono">{winFilename}</code>.</li>
                <li>Verify hash with <code className="font-mono">Get-FileHash -Algorithm SHA256</code> in PowerShell against GitHub Release checksums.</li>
                <li>If Microsoft SmartScreen prompts on first launch, choose <strong>More info → Run anyway</strong> after confirming the hash.</li>
              </ol>
            )}
          </Card>
        </motion.div>

        <motion.div {...revealProps(reduced, 0.08)}>
          <Card>
            <h2 className="font-[var(--font-display)] text-lg font-bold">
              Why Install Desktop vs. Web?
            </h2>
            <div className="mt-4 grid gap-4 md:grid-cols-3 text-xs text-[var(--text-secondary)]">
              <div className="flex items-start gap-2">
                <CheckCircle2 className="h-4 w-4 text-[var(--brand)] shrink-0 mt-0.5" />
                <span>Bundled FastAPI + Leontief Python sidecar running offline on localhost</span>
              </div>
              <div className="flex items-start gap-2">
                <CheckCircle2 className="h-4 w-4 text-[var(--brand)] shrink-0 mt-0.5" />
                <span>Import multi-GB EcoSpold v1 &amp; openLCA databases into local disk packs</span>
              </div>
              <div className="flex items-start gap-2">
                <CheckCircle2 className="h-4 w-4 text-[var(--brand)] shrink-0 mt-0.5" />
                <span>Identical canvas interface and JSON-LD export compatibility with the web app</span>
              </div>
            </div>
          </Card>
        </motion.div>
      </section>

      <SiteFooter />
    </div>
  );
}
