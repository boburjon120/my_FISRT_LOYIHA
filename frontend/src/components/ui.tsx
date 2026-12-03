import type { ReactNode } from "react";
import { useI18n } from "../hooks/useI18n";

export function Card({ children, className = "", onClick }: { children: ReactNode; className?: string; onClick?: () => void }) {
  return (
    <div className={`card ${onClick ? "card-clickable" : ""} ${className}`} onClick={onClick} role={onClick ? "button" : undefined} tabIndex={onClick ? 0 : undefined}>
      {children}
    </div>
  );
}

export function Button({
  children, onClick, variant = "gold", disabled, type = "button", block,
}: { children: ReactNode; onClick?: () => void; variant?: "gold" | "emerald" | "ghost" | "danger"; disabled?: boolean; type?: "button" | "submit"; block?: boolean }) {
  return (
    <button type={type} className={`btn btn-${variant} ${block ? "btn-block" : ""}`} onClick={onClick} disabled={disabled}>
      {children}
    </button>
  );
}

export function Loader() {
  const { t } = useI18n();
  return (
    <div className="loader" role="status">
      <div className="loader-star">★</div>
      <span>{t("app.loading")}</span>
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  const { t } = useI18n();
  return (
    <Card className="error-box">
      <p>⚠️ {error.message || t("app.error")}</p>
      {onRetry && <Button variant="ghost" onClick={onRetry}>{t("app.retry")}</Button>}
    </Card>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}

export function Tabs<T extends string>({ value, options, onChange }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div className="tabs" role="tablist">
      {options.map((o) => (
        <button key={o.value} role="tab" aria-selected={o.value === value} className={o.value === value ? "tab active" : "tab"} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function SectionTitle({ children }: { children: ReactNode }) {
  return <h2 className="section-title">{children}</h2>;
}
