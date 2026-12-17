import type { ReactNode } from "react";

type Tone = "emerald" | "lime" | "amber" | "coral" | "blue" | "neutral";

const TONE_MAP: Record<Tone, string> = {
  emerald: "bg-[rgba(30,117,80,0.18)] text-[var(--material)] border-[rgba(52,211,153,0.3)]",
  lime: "bg-[rgba(183,228,123,0.15)] text-[var(--credit)] border-[rgba(183,228,123,0.34)]",
  amber: "bg-[rgba(251,191,36,0.14)] text-[var(--energy)] border-[rgba(251,191,36,0.32)]",
  coral: "bg-[rgba(251,113,133,0.14)] text-[var(--emission)] border-[rgba(251,113,133,0.32)]",
  blue: "bg-[rgba(96,165,250,0.14)] text-[var(--product)] border-[rgba(96,165,250,0.32)]",
  neutral: "bg-[var(--bg-muted)] text-[var(--text-secondary)] border-[var(--border)]",
};

export function Badge({
  tone = "neutral",
  className = "",
  children,
}: {
  tone?: Tone;
  className?: string;
  children: ReactNode;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${TONE_MAP[tone]} ${className}`}
    >
      {children}
    </span>
  );
}
