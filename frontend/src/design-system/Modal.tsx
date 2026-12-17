import { X } from "lucide-react";
import { useEffect, type ReactNode } from "react";

interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  badge?: string;
  maxWidthClass?: string;
  backdropId?: string;
  cardClassName?: string;
  closeButtonId?: string;
  headerActions?: ReactNode;
  contentClassName?: string;
  children: ReactNode;
}

export function Modal({
  open,
  onClose,
  title,
  subtitle,
  badge,
  maxWidthClass = "max-w-4xl",
  backdropId,
  cardClassName,
  closeButtonId,
  headerActions,
  contentClassName = "flex-1 overflow-y-auto p-5",
  children,
}: ModalProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      id={backdropId}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-3 sm:p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className={
          cardClassName ||
          `w-full ${maxWidthClass} max-h-[88vh] flex flex-col overflow-hidden rounded-2xl border border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-2xl`
        }
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] px-5 py-3.5 bg-[var(--bg-elevated)] shrink-0">
          <div className="min-w-0">
            {badge ? (
              <span className="inline-flex items-center rounded-full border border-[var(--border-strong)] bg-[var(--brand-soft)] px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--accent)] mb-1">
                {badge}
              </span>
            ) : null}
            <h2 className="font-[var(--font-display)] text-base font-bold leading-snug">{title}</h2>
            {subtitle && <p className="mt-0.5 text-xs text-[var(--text-secondary)]">{subtitle}</p>}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {headerActions}
            <button
              id={closeButtonId}
              type="button"
              onClick={onClose}
              aria-label="Close dialog"
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-transparent text-[var(--text-secondary)] hover:bg-[var(--brand-soft)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
        <div className={contentClassName}>{children}</div>
      </div>
    </div>
  );
}
