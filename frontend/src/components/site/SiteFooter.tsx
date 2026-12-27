export function SiteFooter({
  onOpenGlossary,
}: {
  onOpenGlossary?: () => void;
}) {
  return (
    <footer className="border-t border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-secondary)] px-4 py-12 sm:px-6">
      <div className="mx-auto grid max-w-7xl gap-8 md:grid-cols-12">
        <div className="md:col-span-5 space-y-3">
          <a
            href="/index.html"
            className="inline-flex items-center gap-2.5 font-[var(--font-display)] text-sm font-bold text-[var(--text-primary)]"
          >
            <img src="/assets/logo-64.png" alt="EcoLens" width={24} height={24} className="h-6 w-6 rounded-md" />
            <span>EcoLens</span>
          </a>
          <p className="max-w-sm text-xs leading-relaxed">
            Visual Life Cycle Assessment platform pairing node-and-edge process modeling, indexed
            EcoSpold &amp; openLCA databases, inspectable Leontief matrix math, and a guided LCA Agent.
          </p>
          <p className="font-mono text-[11px] text-[var(--text-muted)]">
            Apache License 2.0 (Apache-2.0) · Stateless Workspace &amp; Local Desktop
          </p>
        </div>

        <div className="md:col-span-7 grid grid-cols-2 sm:grid-cols-3 gap-6 text-xs">
          <div className="space-y-2">
            <div className="font-semibold text-[var(--text-primary)]">Platform</div>
            <ul className="space-y-1.5 list-none p-0 m-0">
              <li><a href="/product/" className="hover:text-[var(--text-primary)]">Product Architecture</a></li>
              <li><a href="/how-it-works/" className="hover:text-[var(--text-primary)]">How It Works</a></li>
              <li><a href="/use-cases/" className="hover:text-[var(--text-primary)]">Solutions &amp; Use Cases</a></li>
              <li><a href="/app.html?agent=1" className="hover:text-[var(--text-primary)]">Guided LCA Agent</a></li>
              <li><a href="/why-ecolens.html" className="hover:text-[var(--text-primary)]">Why EcoLens</a></li>
            </ul>
          </div>

          <div className="space-y-2">
            <div className="font-semibold text-[var(--text-primary)]">Resources</div>
            <ul className="space-y-1.5 list-none p-0 m-0">
              <li><a href="/structures/" className="hover:text-[var(--text-primary)]">Starting Structures</a></li>
              <li><a href="/examples/" className="hover:text-[var(--text-primary)]">Worked Examples</a></li>
              <li><a href="/methodology/" className="hover:text-[var(--text-primary)]">Scientific Methodology</a></li>
              <li>
                {onOpenGlossary ? (
                  <button
                    id="btn-footer-glossary"
                    type="button"
                    onClick={onOpenGlossary}
                    className="hover:text-[var(--text-primary)] cursor-pointer bg-transparent border-0 p-0 text-inherit"
                  >
                    LCA Glossary
                  </button>
                ) : (
                  <a href="/learn/" className="hover:text-[var(--text-primary)]">
                    Learn &amp; Glossary
                  </a>
                )}
              </li>
            </ul>
          </div>

          <div className="space-y-2">
            <div className="font-semibold text-[var(--text-primary)]">Access</div>
            <ul className="space-y-1.5 list-none p-0 m-0">
              <li><a href="/app.html" className="hover:text-[var(--text-primary)]">Launch Web Editor</a></li>
              <li><a href="/desktop/" className="hover:text-[var(--text-primary)]">Desktop Installers (macOS / Win)</a></li>
            </ul>
          </div>
        </div>
      </div>
    </footer>
  );
}
