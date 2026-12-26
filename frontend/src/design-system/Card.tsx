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
    ? "cursor-pointer transition-[transform,border-color,box-shadow,background-color] duration-[var(--motion-fast)] ease-[var(--ease-canopy)] hover:-translate-y-0.5 hover:border-[var(--border-strong)] hover:shadow-[var(--shadow-md)] focus-within:border-[var(--accent)] focus-within:shadow-[0_0_0_3px_var(--node-focus-ring)] active:translate-y-0"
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
