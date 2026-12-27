import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "lime" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  children: ReactNode;
}

const VARIANT_CLASSES: Record<Variant, string> = {
  primary:
    "bg-[var(--brand)] text-[var(--brand-contrast)] border-[var(--brand)] hover:bg-[var(--brand-hover)] hover:border-[var(--brand-hover)] shadow-sm",
  lime:
    "bg-[var(--accent)] text-[var(--accent-contrast)] border-[var(--accent)] font-semibold hover:brightness-105 shadow-sm",
  secondary:
    "bg-[var(--bg-elevated)] text-[var(--text-primary)] border-[var(--border)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-active)]",
  ghost:
    "bg-transparent text-[var(--text-secondary)] border-transparent hover:bg-[var(--brand-soft)] hover:text-[var(--text-primary)]",
  danger:
    "bg-[var(--err-soft)] text-[var(--err)] border-[var(--err)] hover:brightness-110",
};

const SIZE_CLASSES: Record<Size, string> = {
  sm: "h-8 px-3 text-xs rounded-lg gap-1.5",
  md: "h-9 px-4 text-sm rounded-xl gap-2",
  lg: "h-11 px-5 text-sm rounded-xl gap-2.5 font-semibold",
};

export function Button({
  variant = "secondary",
  size = "md",
  className = "",
  type = "button",
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center whitespace-nowrap shrink-0 border font-medium transition-[background-color,border-color,color,transform,box-shadow] duration-[var(--motion-fast)] ease-[var(--ease-canopy)] active:translate-y-px focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] disabled:opacity-50 disabled:pointer-events-none cursor-pointer ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}
