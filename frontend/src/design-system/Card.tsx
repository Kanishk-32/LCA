import type { HTMLAttributes, ReactNode } from "react";

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  elevated?: boolean;
  interactive?: boolean;
  children: ReactNode;
}

export function Card({
  elevated = false,
  interactive = false,
  className = "",
  children,
  ...rest
}: CardProps) {
  const surface = elevated ? "bg-[var(--bg-elevated)]" : "bg-[var(--bg-surface)]";
  const hover = interactive
    ? "transition-all duration-200 hover:-translate-y-0.5 hover:border-[var(--border-strong)]"
    : "";
  return (
    <div
      className={`rounded-2xl border border-[var(--border)] p-4 ${surface} ${hover} ${className}`}
      {...rest}
    >
      {children}
    </div>
  );
}
