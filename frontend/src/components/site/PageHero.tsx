import type { ReactNode } from "react";
import { motion, useReducedMotion } from "motion/react";
import { CANOPY_EASE, MOTION_DURATIONS } from "./motion";
import { SiteNav, type NavActiveKey } from "./SiteNav";

interface PageHeroProps {
  active: NavActiveKey;
  eyebrow: string;
  title: string;
  description: string;
  imageSrc: string;
  imageAlt: string;
  actions?: ReactNode;
  meta?: ReactNode;
  onImportJson?: () => void;
  onOpenGlossary?: () => void;
}

export function PageHero({
  active,
  eyebrow,
  title,
  description,
  imageSrc,
  imageAlt,
  actions,
  meta,
  onImportJson,
  onOpenGlossary,
}: PageHeroProps) {
  const reduced = Boolean(useReducedMotion());

  return (
    <section className="relative overflow-hidden bg-[var(--bg-app)] text-[var(--text-primary)] border-b border-[var(--border)]">
      <SiteNav
        active={active}
        transparentHero
        onImportJson={onImportJson}
        onOpenGlossary={onOpenGlossary}
      />

      <div className="fade-group absolute inset-0 pointer-events-none">
        <img
          src={imageSrc}
          alt={imageAlt}
          loading="eager"
          decoding="async"
          className="h-full w-full object-cover opacity-15 dark:opacity-30"
        />
        <div
          className="absolute inset-0"
          style={{
            background:
              "linear-gradient(135deg, color-mix(in srgb, var(--bg-app) 96%, transparent) 0%, color-mix(in srgb, var(--bg-app) 90%, transparent) 38%, color-mix(in srgb, var(--bg-app) 84%, transparent) 68%, color-mix(in srgb, var(--bg-subtle) 92%, transparent) 100%)",
          }}
        />
      </div>

      <div id="main-content" tabIndex={-1} className="relative mx-auto max-w-7xl px-4 py-14 sm:px-6 sm:py-20 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]">
        <motion.div
          initial={reduced ? false : { opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: MOTION_DURATIONS.expressive, ease: CANOPY_EASE }}
          className="max-w-3xl"
        >
          <span className="inline-flex items-center gap-2 rounded-full border border-[var(--border-strong)] bg-[var(--bg-surface)]/85 px-3 py-1 font-mono text-[11px] uppercase tracking-wider text-[var(--brand)] dark:text-[#B7E47B]">
            <span className="h-1.5 w-1.5 rounded-full bg-[var(--brand)] dark:bg-[#B7E47B]" />
            {eyebrow}
          </span>
          <h1 className="mt-4 font-[var(--font-display)] text-3xl sm:text-5xl font-extrabold tracking-tight leading-[1.06] text-[var(--text-primary)]">
            {title}
          </h1>
          <p className="mt-4 text-sm sm:text-base leading-relaxed text-[var(--text-secondary)]">
            {description}
          </p>
          {actions && <div className="mt-6 flex flex-wrap items-center gap-3">{actions}</div>}
          {meta && <div className="mt-6 pt-5 border-t border-[var(--border)]">{meta}</div>}
        </motion.div>
      </div>
    </section>
  );
}
