import { useEffect, useState } from "react";
import { AnimatedTree } from "../components/AnimatedTree";
import type { Page } from "../components/BottomNav";
import { Card } from "../components/ui";
import { LANGUAGES, useI18n } from "../hooks/useI18n";
import type { Profile } from "../services/api";

const NEW_YEAR = new Date(2027, 0, 1, 0, 0, 0).getTime(); // local midnight

function useCountdown() {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(id);
  }, []);
  const diff = Math.max(0, NEW_YEAR - now);
  return { done: diff === 0, d: Math.floor(diff / 86_400_000), h: Math.floor(diff / 3_600_000) % 24, m: Math.floor(diff / 60_000) % 60 };
}

const FEATURES: { key: string; icon: string; page: Page; sub?: string }[] = [
  { key: "tree", icon: "🎄", page: "tree" },
  { key: "quiz", icon: "🎁", page: "games", sub: "quiz" },
  { key: "gift", icon: "🎅", page: "gifts", sub: "send" },
  { key: "card", icon: "💌", page: "gifts", sub: "card" },
  { key: "prediction", icon: "✨", page: "games", sub: "predictions" },
  { key: "leaderboard", icon: "🏆", page: "games", sub: "leaderboard" },
];

export function HomePage({ profile, go, onLanguage }: { profile: Profile; go: (p: Page, sub?: string) => void; onLanguage: (l: string) => void }) {
  const { t, lang } = useI18n();
  const c = useCountdown();
  return (
    <div className="page">
      <header className="home-header">
        <div className="lang-chips">
          {LANGUAGES.map((l) => (
            <button key={l.code} className={l.code === lang ? "chip active" : "chip"} onClick={() => onLanguage(l.code)} aria-label={l.label}>
              {l.code.toUpperCase()}
            </button>
          ))}
        </div>
        <button className="avatar" onClick={() => go("profile")} aria-label={t("nav.profile")}>
          {profile.name.slice(0, 1).toUpperCase()}
        </button>
      </header>

      <section className="hero">
        <AnimatedTree size={170} />
        <h1 className="brand">QORBOBO <span>2027</span></h1>
        <p className="slogan">{t("app.slogan")}</p>
      </section>

      <Card className="welcome">
        <h2>{t("home.hello", { name: profile.name })}</h2>
        <p>{t("home.subtitle")}</p>
        <div className="countdown" aria-live="polite">
          {c.done ? (
            <strong>{t("home.happy_new_year")}</strong>
          ) : (
            <>
              <span className="countdown-label">{t("home.countdown")}</span>
              <span className="countdown-value">
                {c.d}{t("home.days")} {c.h}{t("home.hours")} {c.m}{t("home.minutes")}
              </span>
            </>
          )}
        </div>
      </Card>

      <div className="feature-grid">
        {FEATURES.map((f) => (
          <Card key={f.key} className="feature" onClick={() => go(f.page, f.sub)}>
            <span className="feature-icon">{f.icon}</span>
            <strong>{t(`home.${f.key}_title`)}</strong>
            <small>{t(`home.${f.key}_desc`)}</small>
          </Card>
        ))}
      </div>
    </div>
  );
}
