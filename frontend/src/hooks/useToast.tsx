import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { haptic } from "../services/telegram";

const Ctx = createContext<(msg: string, kind?: "ok" | "error") => void>(() => undefined);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<{ msg: string; kind: string; id: number } | null>(null);
  const show = useCallback((msg: string, kind: "ok" | "error" = "ok") => {
    haptic(kind === "ok" ? "success" : "error");
    const id = Date.now();
    setToast({ msg, kind, id });
    setTimeout(() => setToast((t) => (t?.id === id ? null : t)), 2600);
  }, []);
  return (
    <Ctx.Provider value={show}>
      {children}
      {toast && <div className={`toast toast-${toast.kind}`} role="status">{toast.msg}</div>}
    </Ctx.Provider>
  );
}

export const useToast = () => useContext(Ctx);
