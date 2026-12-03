import { useEffect, useState } from "react";
import { ShareBox } from "../components/ShareBox";
import { Button, Card, Empty, ErrorBox, Loader, SectionTitle } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useI18n } from "../hooks/useI18n";
import { useToast } from "../hooks/useToast";
import { api, ApiError, imageUrl, type Tree, type TreeMessage, type TreeMeta } from "../services/api";
import { haptic } from "../services/telegram";

const THEME_COLORS: Record<string, string> = {
  classic: "linear-gradient(135deg,#145c38,#1c2d5a)",
  golden: "linear-gradient(135deg,#b8912a,#3d2b0b)",
  ice: "linear-gradient(135deg,#8fd0ec,#1a4a74)",
  emerald: "linear-gradient(135deg,#12a477,#0a3a2b)",
  neon: "linear-gradient(135deg,#39ff88,#200c40)",
  premium: "linear-gradient(135deg,#e8c15c,#141b3a)",
};
const DECO_ICONS: Record<string, string> = { ball: "🔴", star: "⭐", bell: "🔔", candy: "🍭", gift: "🎁", snowflake: "❄️", heart: "💖" };

function TreeImage({ tree }: { tree: Tree }) {
  const [loaded, setLoaded] = useState(false);
  return (
    <div className={`tree-image ${loaded ? "loaded" : ""}`}>
      {!loaded && <div className="tree-image-skeleton">🎄</div>}
      <img src={imageUrl(tree.image_url)} alt={tree.display_name} onLoad={() => setLoaded(true)} />
    </div>
  );
}

function Stats({ tree }: { tree: Tree }) {
  const { t } = useI18n();
  const reactions = Object.values(tree.reactions).reduce((a, b) => a + b, 0);
  return (
    <div className="stats-row">
      <div><strong>{tree.messages}</strong><small>{t("tree.greetings")}</small></div>
      <div><strong>{tree.decorations}</strong><small>{t("tree.decorations")}</small></div>
      <div><strong>{reactions}</strong><small>{t("tree.reactions")}</small></div>
      {tree.is_owner && <div><strong>{tree.views}</strong><small>{t("tree.visits")}</small></div>}
    </div>
  );
}

function TreeWizard({ meta, initial, onDone }: { meta: TreeMeta; initial?: Tree; onDone: (t: Tree) => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const [step, setStep] = useState(0); // 0 = name, 1..10 = questions, 11 = theme
  const [name, setName] = useState(initial?.display_name ?? "");
  const [answers, setAnswers] = useState<string[]>(meta.questions.map((_, i) => initial?.answers[`q${i + 1}`] ?? ""));
  const [theme, setTheme] = useState(initial?.theme ?? "classic");
  const [busy, setBusy] = useState(false);
  const total = meta.questions.length;

  const canNext = step === 0 ? name.trim().length >= 2 : step <= total ? answers[step - 1].trim().length > 0 : true;
  const submit = async () => {
    setBusy(true);
    try {
      const tree = await api.post<Tree>("/trees", { display_name: name.trim(), answers: answers.map((a) => a.trim()), theme });
      haptic("success");
      onDone(tree);
    } catch (e) {
      toast((e as Error).message || t("app.error"), "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="wizard">
      <SectionTitle>{t("tree.create_title")}</SectionTitle>
      <div className="progress"><div style={{ width: `${(step / (total + 1)) * 100}%` }} /></div>
      {step === 0 && (
        <label className="field">
          <span>{t("tree.name_label")}</span>
          <input value={name} maxLength={64} onChange={(e) => setName(e.target.value)} autoFocus />
        </label>
      )}
      {step >= 1 && step <= total && (
        <label className="field">
          <span className="muted">{t("tree.question_of", { n: step, total })}</span>
          <strong className="question">{meta.questions[step - 1]}</strong>
          <input
            value={answers[step - 1]}
            maxLength={120}
            placeholder={t("tree.answer_placeholder")}
            onChange={(e) => setAnswers((a) => a.map((v, i) => (i === step - 1 ? e.target.value : v)))}
            onKeyDown={(e) => { if (e.key === "Enter" && canNext) setStep(step + 1); }}
            autoFocus
          />
        </label>
      )}
      {step === total + 1 && (
        <>
          <span className="muted">{t("tree.theme_label")}</span>
          <div className="theme-grid">
            {meta.themes.map((th) => (
              <button key={th} className={th === theme ? "theme-swatch active" : "theme-swatch"} style={{ background: THEME_COLORS[th] }} onClick={() => setTheme(th)}>
                {t(`tree.themes.${th}`)}
              </button>
            ))}
          </div>
        </>
      )}
      <div className="row">
        {step > 0 && <Button variant="ghost" onClick={() => setStep(step - 1)}>{t("app.back")}</Button>}
        {step <= total ? (
          <Button onClick={() => setStep(step + 1)} disabled={!canNext}>{t("app.next")}</Button>
        ) : (
          <Button onClick={submit} disabled={busy}>{initial ? t("tree.recreate") : t("tree.create")}</Button>
        )}
      </div>
    </Card>
  );
}

function MyMessages({ token }: { token: string }) {
  const { t } = useI18n();
  const { data, loading } = useAsync(() => api.get<TreeMessage[]>(`/trees/${token}/messages`), [token]);
  if (loading) return <Loader />;
  return (
    <Card>
      <SectionTitle>💌 {t("tree.messages_title")}</SectionTitle>
      {!data?.length ? <Empty>{t("tree.no_messages")}</Empty> : (
        <ul className="messages">
          {data.map((m) => (
            <li key={m.id}><strong>{m.author}</strong><p>{m.text}</p></li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function MyTree() {
  const { t } = useI18n();
  const meta = useAsync(() => api.get<TreeMeta>("/trees/meta"), []);
  const tree = useAsync(() => api.get<Tree | null>("/trees/me"), []);
  const [editing, setEditing] = useState(false);

  if (meta.loading || tree.loading) return <Loader />;
  if (meta.error || tree.error) return <ErrorBox error={(meta.error ?? tree.error)!} onRetry={() => { meta.reload(); tree.reload(); }} />;
  if (!tree.data || editing)
    return <TreeWizard meta={meta.data!} initial={tree.data ?? undefined} onDone={(tr) => { setEditing(false); tree.setData(tr); }} />;
  const tr = tree.data;
  return (
    <>
      <Card className="tree-card">
        <TreeImage tree={tr} />
        <Stats tree={tr} />
        <ShareBox link={tr.link} text={t("tree.share_text")} />
        <Button variant="ghost" block onClick={() => setEditing(true)}>✏️ {t("tree.recreate")}</Button>
      </Card>
      <MyMessages token={tr.token} />
    </>
  );
}

function TreeVisit({ token, onOwnTree }: { token: string; onOwnTree: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const meta = useAsync(() => api.get<TreeMeta>("/trees/meta"), []);
  const tree = useAsync(() => api.get<Tree>(`/trees/${token}?visit=true`), [token]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (tree.data?.is_owner) onOwnTree();
  }, [tree.data, onOwnTree]);

  const refresh = async () => tree.setData(await api.get<Tree>(`/trees/${token}`));
  const run = async (fn: () => Promise<unknown>, ok?: string) => {
    setBusy(true);
    try {
      await fn();
      if (ok) toast(ok);
      await refresh();
    } catch (e) {
      toast((e as ApiError).message || t("app.error"), "error");
    } finally {
      setBusy(false);
    }
  };

  if (tree.loading || meta.loading) return <Loader />;
  if (tree.error) return <ErrorBox error={new Error(t("tree.not_found"))} />;
  const tr = tree.data!;
  if (tr.is_owner) return null;
  return (
    <>
      <Card className="tree-card">
        <SectionTitle>🎄 {t("tree.visiting", { name: tr.display_name })}</SectionTitle>
        <TreeImage tree={tr} />
        <Stats tree={tr} />
      </Card>
      <Card>
        <SectionTitle>💌 {t("tree.greetings")}</SectionTitle>
        <textarea value={text} maxLength={300} rows={3} placeholder={t("tree.greet_placeholder")} onChange={(e) => setText(e.target.value)} />
        <Button block disabled={busy || text.trim().length < 2} onClick={() => run(() => api.post(`/trees/${token}/messages`, { text }), t("tree.greet_sent")).then(() => setText(""))}>
          {t("app.send")}
        </Button>
      </Card>
      <Card>
        <SectionTitle>🎀 {tr.decorated_by_me ? t("tree.decorated") : t("tree.decorate")}</SectionTitle>
        {!tr.decorated_by_me && (
          <div className="deco-grid">
            {meta.data!.decorations.map((d) => (
              <button key={d} className="deco" disabled={busy} onClick={() => run(() => api.post(`/trees/${token}/decorations`, { kind: d }), "🎉")}>
                <span>{DECO_ICONS[d]}</span><small>{t(`tree.deco.${d}`)}</small>
              </button>
            ))}
          </div>
        )}
        <SectionTitle>{t("tree.react")}</SectionTitle>
        <div className="reaction-row">
          {meta.data!.reactions.map((r) => (
            <button key={r} className={tr.my_reaction === r ? "reaction active" : "reaction"} disabled={busy} onClick={() => run(() => api.post(`/trees/${token}/reactions`, { emoji: r }))}>
              {r} <small>{tr.reactions[r] ?? 0}</small>
            </button>
          ))}
        </div>
      </Card>
      <Card>
        <SectionTitle>📝 {t("tree.about", { name: tr.display_name })}</SectionTitle>
        <ul className="about">
          {meta.data!.questions.map((q, i) =>
            tr.answers[`q${i + 1}`] ? (<li key={i}><small>{q}</small><p>{tr.answers[`q${i + 1}`]}</p></li>) : null,
          )}
        </ul>
      </Card>
      <Button block variant="emerald" onClick={onOwnTree}>🎄 {t("tree.own_tree_cta")}</Button>
    </>
  );
}

export function TreePage({ visitToken, clearVisit }: { visitToken: string | null; clearVisit: () => void }) {
  return <div className="page">{visitToken ? <TreeVisit token={visitToken} onOwnTree={clearVisit} /> : <MyTree />}</div>;
}
