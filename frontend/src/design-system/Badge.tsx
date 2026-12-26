import type { ReactNode } from "react";

type Tone = "emerald" | "lime" | "amber" | "coral" | "blue" | "neutral";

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
    <span className={`ds-badge ds-badge--${tone} ${className}`}>
      {children}
    </span>
  );
}
