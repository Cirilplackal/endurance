// Button: primary (white fill, one per view), secondary (outline), ghost (text) and danger (alert outline).
import type { ButtonHTMLAttributes } from "react";

/** The four looks a button can have. */
export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";

const VARIANT_CLASS: Record<ButtonVariant, string> = {
  primary: "bg-ink-1 text-canvas hover:bg-ink-2",
  secondary: "border border-line-strong text-ink-1 hover:bg-raised",
  ghost: "text-ink-2 hover:text-ink-1",
  danger: "border border-signal-alert text-signal-alert hover:bg-raised",
};

/** A 28 px high button. Its label should start with a verb. */
export function Button({
  variant = "secondary",
  className = "",
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant }) {
  return (
    <button
      type={type}
      className={`inline-flex h-7 items-center justify-center gap-1.5 rounded-control px-3 text-[12px] leading-4 font-medium outline-none transition-colors duration-[120ms] focus-visible:ring-1 focus-visible:ring-signal-select disabled:cursor-not-allowed disabled:opacity-40 ${VARIANT_CLASS[variant]} ${className}`}
      {...props}
    />
  );
}
