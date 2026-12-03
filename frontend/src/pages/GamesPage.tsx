import { useEffect, useState } from "react";
import { ShareBox } from "../components/ShareBox";
import { Button, Card, Empty, ErrorBox, Loader, SectionTitle, Tabs } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useI18n } from "../hooks/useI18n";
import { useToast } from "../hooks/useToast";
import {
  api, ApiError, imageUrl,
  type BankQuestion, type BoardRow, type Prediction, type QuizFull, type QuizResult, type QuizSummary, type RankedResult,
} from "../services/api";
import { haptic } from "../services/telegram";

type Sub = "quiz" | "predictions" | "leaderboard";
const QUIZ_SIZE = 10;

// ---------------------------------------------------------------- quiz creation
function QuizCreator({ onCreated, onCancel }: { onCreated: (q: QuizSummary) => void; onCancel: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const bank = useAsync(() => api.get<BankQuestion[]>("/quizzes/bank"), []);
  const [queue, setQueue] = useState<BankQuestion[]>([]);
  const [picked, setPicked] = useState<{ q: BankQuestion; correct: number }[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (bank.data) setQueue([...bank.data].sort(() => Math.random() - 0.5));
  }, [bank.data]);

  if (bank.loading) return <Loader />;
  if (bank.error) return <ErrorBox error={bank.error} onRetry={bank.reload} />;
  const current = queue[0];

  const pick = async (index: number) => {
    haptic();
    const next = [...picked, { q: current, correct: index }];
    setPicked(next);
    setQueue(queue.slice(1));
    if (next.length < QUIZ_SIZE && queue.length > 1) return;
    setBusy(true);
    try {
      const quiz = await api.post<QuizSummary>("/quizzes", {
        questions: next.map(({ q, correct }) => ({ text: q.text, options: q.options, correct_index: correct, bank_key: q.key })),
      });
      toast(t("games.quiz_created"));
      onCreated(quiz);
    } catch (e) {
      toast((e as Error).message || t("app.error"), "error");
    } finally {
      setBusy(false);
    }
  };

  if (!current || busy) return <Loader />;
  return (
    <Card className="wizard">
      <div className="row space-between">
        <span className="muted">{t("games.progress", { n: picked.length + 1, total: QUIZ_SIZE })}</span>
        <button className="link" onClick={onCancel}>{t("app.cancel")}</button>
      </div>
      <div className="progress"><div style={{ width: `${(picked.length / QUIZ_SIZE) * 100}%` }} /></div>
      <strong className="question">{current.text}</strong>
      <small className="muted">{t("games.pick_correct")}</small>
      <div className="options">
        {current.options.map((o, i) => (<button key={o} className="option" onClick={() => pick(i)}>{o}</button>))}
      </div>
      {queue.length > QUIZ_SIZE - picked.length && (
        <Button variant="ghost" onClick={() => setQueue([...queue.slice(1), current])}>🔀 {t("games.skip_question")}</Button>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- taking a quiz
function QuizTaker({ token, onClose }: { token: string; onClose: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const quiz = useAsync(() => api.get<QuizFull>(`/quizzes/${token}`), [token]);
  const [answers, setAnswers] = useState<Record<number, number>>({});
  const [index, setIndex] = useState(0);
  const [result, setResult] = useState<QuizResult>();

  if (quiz.loading) return <Loader />;
  if (quiz.error) return <ErrorBox error={quiz.error} />;
  const q = quiz.data!;
  if (q.is_owner) return <Card><p>{t("games.own_quiz")}</p><ShareBox link={q.link} text={t("games.quiz_share_text")} /></Card>;
  if (q.already_taken && !result) return <Card><p>✅ {t("games.already_taken")}</p><Button onClick={onClose}>{t("app.back")}</Button></Card>;

  if (result)
    return (
      <Card className="result">
        <div className="big-emoji">{result.percent >= 80 ? "💯" : result.percent >= 50 ? "🙂" : "🤔"}</div>
        <h2>{t("games.score", { score: result.score, total: result.total, percent: result.percent })}</h2>
        <p>🏅 {t("games.rank", { rank: result.rank })}</p>
        <Button onClick={onClose}>{t("games.create_quiz")}</Button>
      </Card>
    );

  const question = q.questions[index];
  const choose = async (optionId: number) => {
    haptic();
    const next = { ...answers, [question.id]: optionId };
    setAnswers(next);
    if (index + 1 < q.questions.length) { setIndex(index + 1); return; }
    try {
      setResult(await api.post<QuizResult>(`/quizzes/${token}/attempt`, { answers: next }));
      haptic("success");
    } catch (e) {
      toast((e as ApiError).message || t("app.error"), "error");
    }
  };
  return (
    <Card className="wizard">
      <SectionTitle>🎁 {t("games.take_title", { name: q.owner_name })}</SectionTitle>
      <span className="muted">{t("games.progress", { n: index + 1, total: q.questions.length })}</span>
      <div className="progress"><div style={{ width: `${(index / q.questions.length) * 100}%` }} /></div>
      <strong className="question">{question.text}</strong>
      <div className="options">
        {question.options.map((o) => (<button key={o.id} className="option" onClick={() => choose(o.id)}>{o.text}</button>))}
      </div>
    </Card>
  );
}

function QuizResults({ token }: { token: string }) {
  const { t } = useI18n();
  const { data, loading } = useAsync(() => api.get<RankedResult[]>(`/quizzes/${token}/results`), [token]);
  if (loading) return <Loader />;
  if (!data?.length) return <Empty>{t("games.no_results")}</Empty>;
  return (
    <ol className="ranking">
      {data.map((r) => (<li key={r.rank}><span>{r.rank <= 3 ? ["🥇", "🥈", "🥉"][r.rank - 1] : `${r.rank}.`} {r.name}</span><strong>{r.score}/{r.total} · {r.percent}%</strong></li>))}
    </ol>
  );
}

function QuizSection({ takeToken, clearTake }: { takeToken: string | null; clearTake: () => void }) {
  const { t } = useI18n();
  const mine = useAsync(() => api.get<QuizSummary[]>("/quizzes/mine"), []);
  const [creating, setCreating] = useState(false);
  const [open, setOpen] = useState<string | null>(null);

  if (takeToken) return <QuizTaker token={takeToken} onClose={() => { clearTake(); setCreating(true); }} />;
  if (creating) return <QuizCreator onCancel={() => setCreating(false)} onCreated={(q) => { setCreating(false); mine.setData([q, ...(mine.data ?? [])]); setOpen(q.token); }} />;
  return (
    <>
      <Button block onClick={() => setCreating(true)}>➕ {t("games.create_quiz")}</Button>
      <SectionTitle>📋 {t("games.my_quizzes")}</SectionTitle>
      {mine.loading ? <Loader /> : !mine.data?.length ? <Empty>{t("games.no_quizzes")}</Empty> : mine.data.map((q) => (
        <Card key={q.token} onClick={open === q.token ? undefined : () => setOpen(q.token)}>
          <div className="row space-between"><strong>{q.title}</strong><small className="muted">{t("games.participants", { count: q.participants })}</small></div>
          {open === q.token && (<><ShareBox link={q.link} text={t("games.quiz_share_text")} /><SectionTitle>📊 {t("games.results")}</SectionTitle><QuizResults token={q.token} /></>)}
        </Card>
      ))}
    </>
  );
}

// ---------------------------------------------------------------- predictions
const CATEGORY_ICONS: Record<string, string> = { love: "❤️", money: "💰", education: "📚", career: "💼", travel: "✈️", luck: "🍀", friendship: "🤝" };

function Predictions() {
  const { t } = useI18n();
  const toast = useToast();
  const [result, setResult] = useState<Prediction>();
  const [last, setLast] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ask = async (category: string | null) => {
    setBusy(true);
    setLast(category);
    try {
      setResult(await api.post<Prediction>("/predictions", { category }));
      haptic("success");
    } catch (e) {
      toast((e as Error).message || t("app.error"), "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <SectionTitle>🔮 {t("games.prediction_pick")}</SectionTitle>
      <div className="category-grid">
        {Object.keys(CATEGORY_ICONS).map((c) => (
          <button key={c} className="category" disabled={busy} onClick={() => ask(c)}>{CATEGORY_ICONS[c]}<small>{t(`games.categories.${c}`)}</small></button>
        ))}
        <button className="category random" disabled={busy} onClick={() => ask(null)}>🎲<small>{t("games.random")}</small></button>
      </div>
      {busy && <Loader />}
      {result && !busy && (
        <Card className="prediction">
          <img src={imageUrl(result.image_url)} alt="" loading="lazy" />
          <h3>{CATEGORY_ICONS[result.category]} {t(`games.categories.${result.category}`)}</h3>
          <p className="prediction-text">{result.text}</p>
          <small className="muted">{t("games.disclaimer")}</small>
          <Button variant="ghost" onClick={() => ask(last)}>🔮 {t("games.another")}</Button>
        </Card>
      )}
    </>
  );
}

// ---------------------------------------------------------------- leaderboard
const BOARDS = ["referrals", "trees", "greetings", "quiz", "activity"] as const;

function Leaderboard() {
  const { t } = useI18n();
  const [board, setBoard] = useState<(typeof BOARDS)[number]>("referrals");
  const [period, setPeriod] = useState<"all" | "daily">("all");
  const { data, loading, error, reload } = useAsync(() => api.get<BoardRow[]>(`/leaderboard/${board}?period=${period}`), [board, period]);
  return (
    <>
      <div className="chips-scroll">
        {BOARDS.map((b) => (<button key={b} className={b === board ? "chip active" : "chip"} onClick={() => setBoard(b)}>{t(`games.boards.${b}`)}</button>))}
      </div>
      <Tabs value={period} onChange={setPeriod} options={[{ value: "all", label: t("games.all") }, { value: "daily", label: t("games.daily") }]} />
      <Card>
        {loading ? <Loader /> : error ? <ErrorBox error={error} onRetry={reload} /> : !data?.length ? <Empty>{t("games.empty_board")}</Empty> : (
          <ol className="ranking">
            {data.map((r) => (
              <li key={r.rank} className={r.is_me ? "me" : ""}>
                <span>{r.rank <= 3 ? ["🥇", "🥈", "🥉"][r.rank - 1] : `${r.rank}.`} {r.name}</span><strong>{r.value}</strong>
              </li>
            ))}
          </ol>
        )}
      </Card>
    </>
  );
}

export function GamesPage({ sub, setSub, takeToken, clearTake }: { sub: string; setSub: (s: string) => void; takeToken: string | null; clearTake: () => void }) {
  const { t } = useI18n();
  const value = (["quiz", "predictions", "leaderboard"].includes(sub) ? sub : "quiz") as Sub;
  return (
    <div className="page">
      <Tabs<Sub> value={value} onChange={setSub} options={[
        { value: "quiz", label: `🎁 ${t("games.quiz")}` },
        { value: "predictions", label: `✨ ${t("games.predictions")}` },
        { value: "leaderboard", label: `🏆 ${t("games.leaderboard")}` },
      ]} />
      {value === "quiz" && <QuizSection takeToken={takeToken} clearTake={clearTake} />}
      {value === "predictions" && <Predictions />}
      {value === "leaderboard" && <Leaderboard />}
    </div>
  );
}
