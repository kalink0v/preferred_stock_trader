import type {
  ButtonHTMLAttributes,
  HTMLAttributes,
  ReactNode,
} from "react";

export type DsCardVariant = "default" | "elevated" | "interactive";

export interface DsCardProps extends HTMLAttributes<HTMLDivElement> {
  variant?: DsCardVariant;
  header?: ReactNode;
  footer?: ReactNode;
}

export type DsButtonVariant = "primary" | "secondary" | "danger" | "ghost";
export type DsButtonSize = "sm" | "md" | "lg";

export interface DsButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: DsButtonVariant;
  size?: DsButtonSize;
  loading?: boolean;
  loadingLabel?: string;
}

export type DsBadgeVariant =
  | "status"
  | "category"
  | "ticker"
  | "gain"
  | "loss"
  | "neutral";

export interface DsBadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: DsBadgeVariant;
}

export type DsTrendTone = "gain" | "loss" | "neutral";

export interface DsStatDisplayProps extends HTMLAttributes<HTMLDivElement> {
  label: ReactNode;
  value: ReactNode;
  delta?: ReactNode;
  trend?: DsTrendTone;
  /** When set, colors the main value (green/red/neutral) instead of primary text. */
  valueTone?: DsTrendTone;
}

export interface DsSectionHeadingProps extends HTMLAttributes<HTMLDivElement> {
  heading: ReactNode;
  subtitle?: ReactNode;
  action?: ReactNode;
}

export type DsPageShellVariant =
  | "dashboard"
  | "detail"
  | "tool"
  | "form"
  | "full-width";

export interface DsPageShellProps extends HTMLAttributes<HTMLElement> {
  variant?: DsPageShellVariant;
}

export interface DsPageHeaderProps extends HTMLAttributes<HTMLElement> {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}

export type DsTableDensity = "compact" | "default";

export interface DsTableProps extends HTMLAttributes<HTMLDivElement> {
  density?: DsTableDensity;
  striped?: boolean;
  hoverable?: boolean;
}

export interface DsFormFieldProps extends HTMLAttributes<HTMLDivElement> {
  label?: ReactNode;
  helpText?: ReactNode;
  error?: ReactNode;
  required?: boolean;
}

export interface DsEmptyStateProps extends HTMLAttributes<HTMLDivElement> {
  heading: ReactNode;
  message?: ReactNode;
  action?: ReactNode;
}

export type DsSkeletonProps = HTMLAttributes<HTMLDivElement>;

export function cx(...classNames: Array<string | undefined | null | false>): string {
  return classNames.filter(Boolean).join(" ");
}
