import { useI18n } from "../hooks/useI18n";
import { useToast } from "../hooks/useToast";
import { shareLink } from "../services/telegram";
import { Button } from "./ui";

export function ShareBox({ link, text }: { link: string; text: string }) {
  const { t } = useI18n();
  const toast = useToast();
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      toast(t("app.copied"));
    } catch {
      toast(link);
    }
  };
  return (
    <div className="share-box">
      <code className="share-link">{link}</code>
      <div className="row">
        <Button onClick={() => shareLink(link, text)}>📤 {t("app.share")}</Button>
        <Button variant="ghost" onClick={copy}>🔗 {t("app.copy")}</Button>
      </div>
    </div>
  );
}
