import { initData } from "./telegram";

const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") ?? "";
let language = "uz";
export const setApiLanguage = (lang: string) => { language = lang; };

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) { super(message); }
}

export const imageUrl = (path: string): string => (path.startsWith("http") ? path : `${BASE}${path}`);

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${BASE}/api${path}`, {
    method,
    headers: {
      Authorization: `tma ${initData()}`,
      "X-Language": language,
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = (data as { detail?: { code?: string; message?: string } }).detail ?? {};
    throw new ApiError(res.status, detail.code ?? "error", detail.message ?? "");
  }
  return data as T;
}

export const api = {
  get: <T>(p: string) => request<T>("GET", p),
  post: <T>(p: string, b?: unknown) => request<T>("POST", p, b ?? {}),
  patch: <T>(p: string, b: unknown) => request<T>("PATCH", p, b),
  del: <T>(p: string) => request<T>("DELETE", p),
};

// ---------------------------------------------------------------- types (mirror backend/app/api/schemas.py)
export interface Profile {
  id: number; telegram_id: number; username: string | null; name: string; display_name: string | null;
  language: string; created_at: string; has_tree: boolean; tree_token: string | null; tree_messages: number;
  quizzes_created: number; quizzes_taken: number; gifts_received: number; gifts_sent: number;
  greetings_sent: number; referrals: number; referral_link: string; achievements: string[];
  is_admin: boolean; bot_username: string;
}
export interface Tree {
  token: string; display_name: string; theme: string; is_owner: boolean; owner_name: string; messages: number;
  decorations: number; reactions: Record<string, number>; views: number; link: string; image_url: string;
  answers: Record<string, string>; my_reaction: string | null; decorated_by_me: boolean;
}
export interface TreeMeta { themes: string[]; questions: string[]; decorations: string[]; reactions: string[] }
export interface TreeMessage { id: number; author: string; text: string; created_at: string }
export interface BankQuestion { key: string; text: string; options: string[] }
export interface QuizSummary { token: string; title: string; participants: number; link: string; created_at: string }
export interface QuizFull {
  token: string; title: string; owner_name: string; is_owner: boolean; already_taken: boolean; link: string;
  questions: { id: number; text: string; options: { id: number; text: string }[] }[];
}
export interface QuizResult { score: number; total: number; percent: number; rank: number }
export interface RankedResult { rank: number; name: string; score: number; total: number; percent: number }
export interface Gift {
  token: string; gift_type: string; message: string; is_anonymous: boolean; sender_name: string | null;
  status: string; created_at: string; opened_at: string | null; image_url: string | null;
}
export interface SentGift {
  token: string; gift_type: string; message: string; is_anonymous: boolean; recipient_name: string | null;
  status: string; created_at: string; link: string;
}
export interface GiftCreated { token: string; link: string; delivered_to: string | null }
export interface Greeting { token: string; recipient_name: string; template: string; image_url: string; created_at: string }
export interface Prediction { id: number; category: string; text: string; image_url: string }
export interface BoardRow { rank: number; name: string; value: number; is_me: boolean }
export type AdminStats = Record<string, number>;
