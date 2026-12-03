import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { I18nProvider } from "./hooks/useI18n";
import { ToastProvider } from "./hooks/useToast";
import { initTelegram } from "./services/telegram";
import "./styles/global.css";

initTelegram();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <I18nProvider>
      <ToastProvider>
        <App />
      </ToastProvider>
    </I18nProvider>
  </StrictMode>,
);
