/* Thin, typed wrapper around the official Telegram WebApp SDK (telegram-web-app.js). */

interface TgUser { id: number; first_name: string; username?: string; language_code?: string }
interface TgWebApp {
  initData: string;
  initDataUnsafe: { user?: TgUser; start_param?: string };
  colorScheme: "light" | "dark";
  themeParams: Record<string, string>;
  platform: string;
  ready(): void;
  expand(): void;
  setHeaderColor?(color: string): void;
  setBackgroundColor?(color: string): void;
  openTelegramLink(url: string): void;
  close(): void;
  openLink(url: string): void;
  showConfirm?(message: string, cb: (ok: boolean) => void): void;
  HapticFeedback?: { impactOccurred(style: string): void; notificationOccurred(type: string): void };
  BackButton?: { show(): void; hide(): void; onClick(cb: () => void): void; offClick(cb: () => void): void };
  isVersionAtLeast?(v: string): boolean;
}

declare global {
  interface Window { Telegram?: { WebApp: TgWebApp } }
}

export const tg: TgWebApp | undefined = window.Telegram?.WebApp;

export function initTelegram(): void {
  if (!tg) return;
  tg.ready();
  tg.expand();
  try {
    tg.setHeaderColor?.("#0a1230");
    tg.setBackgroundColor?.("#0a1230");
  } catch {
    /* older clients */
  }
}

/** Raw signed initData — sent to the backend which validates it. Never trust initDataUnsafe for auth. */
export const initData = (): string => tg?.initData ?? "";

export const isInTelegram = (): boolean => Boolean(tg && tg.initData);

export function startParam(): { kind: string; token: string } | null {
  const url = new URLSearchParams(window.location.search);
  for (const kind of ["tree", "quiz", "gift"]) {
    const token = url.get(kind);
    if (token && /^[A-Za-z0-9]{6,32}$/.test(token)) return { kind, token };
  }
  const raw = tg?.initDataUnsafe.start_param;
  const m = raw?.match(/^(tree|quiz|gift)_([A-Za-z0-9]{6,32})$/);
  return m ? { kind: m[1], token: m[2] } : null;
}

export function haptic(kind: "light" | "success" | "error" = "light"): void {
  const h = tg?.HapticFeedback;
  if (!h) return;
  if (kind === "light") h.impactOccurred("light");
  else h.notificationOccurred(kind);
}

export function shareLink(link: string, text: string): void {
  const url = `https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(text)}`;
  if (tg) tg.openTelegramLink(url);
  else window.open(url, "_blank");
}

export function confirmDialog(message: string): Promise<boolean> {
  return new Promise((resolve) => {
    if (tg?.showConfirm && tg.isVersionAtLeast?.("6.2")) tg.showConfirm(message, resolve);
    else resolve(window.confirm(message));
  });
}

export function initialLanguage(): string {
  const code = tg?.initDataUnsafe.user?.language_code?.slice(0, 2);
  return code === "ru" || code === "en" || code === "uz" ? code : "uz";
}
