import { useCallback, useEffect, useState } from "react";
import { BottomNav, type Page } from "./components/BottomNav";
import { Snowfall } from "./components/Snowfall";
import { Button, ErrorBox, Loader } from "./components/ui";
import { useAsync } from "./hooks/useAsync";
import { useI18n } from "./hooks/useI18n";
import { GamesPage } from "./pages/GamesPage";
import { GiftsPage } from "./pages/GiftsPage";
import { HomePage } from "./pages/HomePage";
import { ProfilePage } from "./pages/ProfilePage";
import { TreePage } from "./pages/TreePage";
import { api, type Profile } from "./services/api";
import { isInTelegram, startParam, tg } from "./services/telegram";

export default function App() {
  const { t, setLang } = useI18n();
  const deepLink = startParam();
  const [page, setPage] = useState<Page>(deepLink ? (deepLink.kind === "tree" ? "tree" : deepLink.kind === "quiz" ? "games" : "gifts") : "home");
  const [sub, setSub] = useState<string>(deepLink?.kind === "quiz" ? "quiz" : deepLink?.kind === "gift" ? "received" : "");
  const [treeToken, setTreeToken] = useState(deepLink?.kind === "tree" ? deepLink.token : null);
  const [quizToken, setQuizToken] = useState(deepLink?.kind === "quiz" ? deepLink.token : null);
  const [giftToken, setGiftToken] = useState(deepLink?.kind === "gift" ? deepLink.token : null);

  const inTelegram = isInTelegram();
  const profile = useAsync(() => (inTelegram ? api.get<Profile>("/me") : Promise.resolve(undefined)), [inTelegram]);

  useEffect(() => {
    if (profile.data) setLang(profile.data.language);
  }, [profile.data?.language]); // eslint-disable-line react-hooks/exhaustive-deps

  const go = useCallback((p: Page, s?: string) => {
    setPage(p);
    setSub(s ?? "");
    window.scrollTo({ top: 0 });
  }, []);

  // Telegram back button returns to the home screen
  useEffect(() => {
    const back = tg?.BackButton;
    if (!back) return;
    const handler = () => go("home");
    if (page === "home") back.hide(); else back.show();
    back.onClick(handler);
    return () => back.offClick(handler);
  }, [page, go]);

  const changeLanguage = async (lang: string) => {
    setLang(lang);
    try {
      profile.setData(await api.patch<Profile>("/me", { language: lang }));
    } catch {
      /* UI language still switches locally */
    }
  };
  const clearTree = useCallback(() => setTreeToken(null), []);

  let content;
  if (!inTelegram) {
    content = (
      <div className="page center">
        <h1 className="brand">QORBOBO <span>2027</span></h1>
        <p>{t("app.not_in_telegram")}</p>
        <Button onClick={() => (window.location.href = `https://t.me/${import.meta.env.VITE_BOT_USERNAME || "Qorbobo2027Bot"}`)}>{t("app.open_bot")}</Button>
      </div>
    );
  } else if (profile.loading && !profile.data) content = <Loader />;
  else if (profile.error) content = <div className="page"><ErrorBox error={profile.error} onRetry={profile.reload} /></div>;
  else if (profile.data) {
    const p = profile.data;
    content = (
      <>
        {page === "home" && <HomePage profile={p} go={go} onLanguage={changeLanguage} />}
        {page === "tree" && <TreePage visitToken={treeToken} clearVisit={clearTree} />}
        {page === "games" && <GamesPage sub={sub} setSub={setSub} takeToken={quizToken} clearTake={() => setQuizToken(null)} />}
        {page === "gifts" && <GiftsPage sub={sub} setSub={setSub} claimToken={giftToken} clearClaim={() => setGiftToken(null)} />}
        {page === "profile" && <ProfilePage profile={p} onChange={profile.setData} onLanguage={changeLanguage} />}
      </>
    );
  }

  return (
    <div className="app">
      <Snowfall />
      <main className="content">{content}</main>
      {inTelegram && profile.data && <BottomNav page={page} onChange={(p) => { if (p === "tree") clearTree(); go(p); }} />}
    </div>
  );
}
