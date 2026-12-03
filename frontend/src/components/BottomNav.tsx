import { useI18n } from "../hooks/useI18n";
import { haptic } from "../services/telegram";

export type Page = "home" | "tree" | "games" | "gifts" | "profile";
const ITEMS: { page: Page; icon: string }[] = [
  { page: "home", icon: "🏠" },
  { page: "tree", icon: "🎄" },
  { page: "games", icon: "🎮" },
  { page: "gifts", icon: "🎁" },
  { page: "profile", icon: "👤" },
];

export function BottomNav({ page, onChange }: { page: Page; onChange: (p: Page) => void }) {
  const { t } = useI18n();
  return (
    <nav className="bottom-nav">
      {ITEMS.map((item) => (
        <button
          key={item.page}
          className={item.page === page ? "nav-item active" : "nav-item"}
          onClick={() => { haptic(); onChange(item.page); }}
          aria-current={item.page === page ? "page" : undefined}
        >
          <span className="nav-icon">{item.icon}</span>
          <span className="nav-label">{t(`nav.${item.page}`)}</span>
        </button>
      ))}
    </nav>
  );
}
