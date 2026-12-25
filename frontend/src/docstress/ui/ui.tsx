import { ChevronLeft, ChevronRight, X, type LucideIcon } from "lucide-react";
import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type RefObject,
  type ButtonHTMLAttributes,
  type HTMLAttributes,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: "sm" | "md";
  icon?: LucideIcon;
  loading?: boolean;
}

export function Button({ variant = "secondary", size = "md", icon: Icon, loading, children, className, ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      className={`ds-btn ds-btn-${variant} ds-btn-${size}${className ? ` ${className}` : ""}`}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading ? <span className="ds-spinner" aria-hidden="true" /> : Icon ? <Icon size={size === "sm" ? 14 : 16} aria-hidden="true" /> : null}
      {children}
    </button>
  );
}

interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  icon: LucideIcon;
  label: string;
  pressed?: boolean;
}

export function IconButton({ icon: Icon, label, pressed, className, ...rest }: IconButtonProps) {
  return (
    <button
      type="button"
      className={`ds-icon-btn${className ? ` ${className}` : ""}`}
      aria-label={label}
      title={label}
      aria-pressed={pressed}
      {...rest}
    >
      <Icon size={16} aria-hidden="true" />
    </button>
  );
}

interface CardProps extends Omit<HTMLAttributes<HTMLElement>, "title"> {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  as?: "section" | "article" | "div";
  pad?: boolean;
}

export function Card({ title, subtitle, actions, as: Tag = "section", pad = true, children, className, ...rest }: CardProps) {
  const id = useId();
  return (
    <Tag className={`ds-card${pad ? "" : " ds-card-flush"}${className ? ` ${className}` : ""}`} aria-labelledby={title ? id : undefined} {...rest}>
      {(title || actions) && (
        <header className="ds-card-head">
          <div>
            {title && (
              <h2 className="ds-card-title" id={id}>
                {title}
              </h2>
            )}
            {subtitle && <p className="ds-card-sub">{subtitle}</p>}
          </div>
          {actions && <div className="ds-card-actions">{actions}</div>}
        </header>
      )}
      {children}
    </Tag>
  );
}

export function Badge({ tone = "neutral", children, title }: { tone?: "neutral" | "accent" | "good" | "bad" | "warn" | "info" | "outline"; children: ReactNode; title?: string }) {
  return (
    <span className={`ds-badge ds-badge-${tone}`} title={title}>
      {children}
    </span>
  );
}

export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; label: ReactNode; title?: string }[];
  onChange: (value: T) => void;
}) {
  return (
    <div className="ds-segmented" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={o.value === value} title={o.title} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function EmptyState({ icon: Icon, title, children, action }: { icon: LucideIcon; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="ds-empty">
      <span className="ds-empty-icon" aria-hidden="true">
        <Icon size={20} />
      </span>
      <p className="ds-empty-title">{title}</p>
      {children && <div className="ds-empty-body">{children}</div>}
      {action && <div className="ds-empty-action">{action}</div>}
    </div>
  );
}

export function Skeleton({ height = 16, width = "100%", className }: { height?: number | string; width?: number | string; className?: string }) {
  return <span className={`ds-skeleton${className ? ` ${className}` : ""}`} style={{ height, width }} aria-hidden="true" />;
}

export function SkeletonCards({ count = 4 }: { count?: number }) {
  return (
    <div className="ds-grid ds-grid-4" aria-busy="true" aria-label="Loading">
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="ds-card">
          <Skeleton height={12} width="40%" />
          <Skeleton height={28} width="55%" className="ds-mt-2" />
          <Skeleton height={10} width="80%" className="ds-mt-2" />
        </div>
      ))}
    </div>
  );
}

/** A label with an explanation on hover and keyboard focus. */
export function Hint({ text, children }: { text: string; children: ReactNode }) {
  return (
    <span className="ds-hint" tabIndex={0} aria-label={text} data-hint={text}>
      {children}
    </span>
  );
}

export function Dialog({
  open,
  title,
  onClose,
  children,
  wide,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const id = useId();
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      if (event.key === "Tab" && ref.current) {
        const items = ref.current.querySelectorAll<HTMLElement>("a[href], button:not([disabled]), input, select, textarea, [tabindex='0']");
        if (!items.length) return;
        const first = items[0]!;
        const last = items[items.length - 1]!;
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      previous?.focus?.();
    };
  }, [open, onClose]);
  if (!open) return null;
  return createPortal(
    <div className="ds-overlay" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div ref={ref} className={`ds-dialog${wide ? " ds-dialog-wide" : ""}`} role="dialog" aria-modal="true" aria-labelledby={id} tabIndex={-1}>
        <header className="ds-dialog-head">
          <h2 id={id}>{title}</h2>
          <IconButton icon={X} label="Close" onClick={onClose} />
        </header>
        <div className="ds-dialog-body">{children}</div>
      </div>
    </div>,
    document.body,
  );
}

export function Pagination({
  page,
  pages,
  onPage,
  total,
  from,
  to,
}: {
  page: number;
  pages: number;
  onPage: (page: number) => void;
  total: number;
  from: number;
  to: number;
}) {
  return (
    <nav className="ds-pagination" aria-label="Pages">
      <span className="ds-muted">
        {total ? `${from}–${to} of ${total}` : "No results"}
      </span>
      <div className="ds-row ds-gap-1">
        <IconButton icon={ChevronLeft} label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)} />
        <span className="ds-page-indicator" aria-live="polite">
          {page} / {Math.max(1, pages)}
        </span>
        <IconButton icon={ChevronRight} label="Next page" disabled={page >= pages} onClick={() => onPage(page + 1)} />
      </div>
    </nav>
  );
}

/** Elapsed seconds since a start time, updated every second while `active`. */
export function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);
  return now;
}

export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="ds-logo-mark">
      <rect width="32" height="32" rx="8" className="ds-logo-bg" />
      <path d="M9.5 7.5h9l4.5 4.5v2.5h-13.5z" className="ds-logo-page" />
      <path d="M18.5 7.5v4.5h4.5" className="ds-logo-fold" />
      <path d="M12 17.5h13.5v6a1.5 1.5 0 0 1-1.5 1.5H13.5a1.5 1.5 0 0 1-1.5-1.5z" className="ds-logo-page" />
      <path d="M7 16h18" className="ds-logo-fault" />
    </svg>
  );
}

/**
 * Keyboard access to a box that scrolls: when its content is wider or taller than the box, it
 * becomes a named, focusable region, so the arrow keys can scroll it. Boxes that fit add no tab stop.
 */
export function useScrollRegion<T extends HTMLElement>(label: string): [RefObject<T | null>, HTMLAttributes<HTMLElement>] {
  const ref = useRef<T>(null);
  const [scrolls, setScrolls] = useState(false);
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    const check = () =>
      setScrolls(element.scrollWidth > element.clientWidth + 1 || element.scrollHeight > element.clientHeight + 1);
    check();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(check);
    observer.observe(element);
    for (const child of Array.from(element.children)) observer.observe(child);
    return () => observer.disconnect();
  }, []);
  return [ref, scrolls ? { tabIndex: 0, role: "region", "aria-label": label } : {}];
}

/** A table or chart that scrolls sideways on narrow screens. */
export function ScrollX({ label, children }: { label: string; children: ReactNode }) {
  const [ref, props] = useScrollRegion<HTMLDivElement>(label);
  return (
    <div ref={ref} className="ds-scroll-x" {...props}>
      {children}
    </div>
  );
}
