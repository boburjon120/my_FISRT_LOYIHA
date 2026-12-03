import { useEffect, useState } from "react";
import { ShareBox } from "../components/ShareBox";
import { Button, Card, Empty, ErrorBox, Loader, SectionTitle, Tabs } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useI18n } from "../hooks/useI18n";
import { useToast } from "../hooks/useToast";
import { api, ApiError, imageUrl, type Gift, type GiftCreated, type Greeting, type SentGift } from "../services/api";
import { haptic } from "../services/telegram";

type Sub = "send" | "received" | "sent" | "card";
const GIFT_ICONS: Record<string, string> = { mystery_box: "🎁", golden_star: "⭐", christmas_card: "💌", friendship: "🤝", winter_surprise: "❄️" };
const TEMPLATES = ["snowy_night", "golden_luxury", "emerald_forest", "ice_crystal", "red_classic", "midnight_fireworks", "candy_cane", "northern_lights"];
const TEMPLATE_BG: Record<string, string> = {
  snowy_night: "#23396e", golden_luxury: "#3a2a09", emerald_forest: "#0d4734", ice_crystal: "#7cc4ea",
  red_classic: "#a3172b", midnight_fireworks: "#1b1240", candy_cane: "#ffe1e4", northern_lights: "#0b2a3a",
};

function SendGift() {
  const { t } = useI18n();
  const toast = useToast();
  const [type, setType] = useState("mystery_box");
  const [message, setMessage] = useState("");
  const [anonymous, setAnonymous] = useState(true);
  const [username, setUsername] = useState("");
  const [created, setCreated] = useState<GiftCreated>();
  const [busy, setBusy] = useState(false);

  const send = async () => {
    setBusy(true);
    try {
      const res = await api.post<GiftCreated>("/gifts", {
        gift_type: type, message, is_anonymous: anonymous, recipient_username: username.trim() || null,
      });
      setCreated(res);
      haptic("success");
    } catch (e) {
      toast((e as Error).message || t("app.error"), "error");
    } finally {
      setBusy(false);
    }
  };

  if (created)
    return (
      <Card className="result">
        <div className="big-emoji gift-bounce">{GIFT_ICONS[type]}</div>
        {created.delivered_to ? <p>{t("gifts.delivered", { name: created.delivered_to })}</p> : (
          <><p>{t("gifts.created_link")}</p><ShareBox link={created.link} text={t("gifts.share_text")} /></>
        )}
        <Button variant="ghost" onClick={() => { setCreated(undefined); setMessage(""); setUsername(""); }}>🎁 {t("gifts.send")}</Button>
      </Card>
    );
  return (
    <Card>
      <SectionTitle>{t("gifts.choose_type")}</SectionTitle>
      <div className="gift-grid">
        {Object.keys(GIFT_ICONS).map((g) => (
          <button key={g} className={g === type ? "gift-option active" : "gift-option"} onClick={() => { haptic(); setType(g); }}>
            <span>{GIFT_ICONS[g]}</span><small>{t(`gifts.types.${g}`)}</small>
          </button>
        ))}
      </div>
      <textarea rows={3} maxLength={300} value={message} placeholder={t("gifts.message_placeholder")} onChange={(e) => setMessage(e.target.value)} />
      <input value={username} maxLength={33} placeholder={t("gifts.username_placeholder")} onChange={(e) => setUsername(e.target.value)} />
      <label className="toggle">
        <input type="checkbox" checked={anonymous} onChange={(e) => setAnonymous(e.target.checked)} />
        <span>{t("gifts.anonymous")}</span>
      </label>
      <Button block disabled={busy} onClick={send}>{t("gifts.send_btn")}</Button>
    </Card>
  );
}

function GiftItem({ gift, onOpened }: { gift: Gift; onOpened: (g: Gift) => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const [opening, setOpening] = useState(false);
  const open = async () => {
    setOpening(true);
    try {
      const [res] = await Promise.all([api.post<Gift>(`/gifts/${gift.token}/open`), new Promise((r) => setTimeout(r, 1200))]);
      haptic("success");
      onOpened(res);
    } catch (e) {
      toast((e as Error).message || t("app.error"), "error");
    } finally {
      setOpening(false);
    }
  };
  const from = gift.is_anonymous ? t("gifts.from_anon") : t("gifts.from", { name: gift.sender_name ?? "" });
  return (
    <Card className="gift-item">
      {gift.status === "opened" && gift.image_url ? (
        <img className="gift-image" src={imageUrl(gift.image_url)} alt="" loading="lazy" />
      ) : (
        <div className={opening ? "big-emoji gift-shake" : "big-emoji"}>{GIFT_ICONS[gift.gift_type]}</div>
      )}
      <strong>{t(`gifts.types.${gift.gift_type}`)}</strong>
      <small className="muted">{from}</small>
      {gift.status === "opened" ? (gift.message && <p>{gift.message}</p>) : (
        <Button disabled={opening} onClick={open}>{opening ? t("gifts.opening") : `🎁 ${t("gifts.open")}`}</Button>
      )}
    </Card>
  );
}

function Received({ claimToken, clearClaim }: { claimToken: string | null; clearClaim: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const list = useAsync(() => api.get<Gift[]>("/gifts/received"), []);

  useEffect(() => {
    if (!claimToken) return;
    api.post<Gift>(`/gifts/${claimToken}/claim`)
      .then(() => { toast(t("gifts.claim_title")); list.reload(); })
      .catch((e: ApiError) => toast(e.message || t("app.error"), "error"))
      .finally(clearClaim);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [claimToken]);

  if (list.loading) return <Loader />;
  if (list.error) return <ErrorBox error={list.error} onRetry={list.reload} />;
  if (!list.data?.length) return <Empty>{t("gifts.empty_received")}</Empty>;
  return (
    <div className="gift-list">
      {list.data.map((g) => (
        <GiftItem key={g.token} gift={g} onOpened={(o) => list.setData(list.data!.map((x) => (x.token === o.token ? o : x)))} />
      ))}
    </div>
  );
}

function Sent() {
  const { t } = useI18n();
  const { data, loading, error, reload } = useAsync(() => api.get<SentGift[]>("/gifts/sent"), []);
  if (loading) return <Loader />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data?.length) return <Empty>{t("gifts.empty_sent")}</Empty>;
  return (
    <Card>
      <ul className="list">
        {data.map((g) => (
          <li key={g.token}>
            <span>{GIFT_ICONS[g.gift_type]} {t(`gifts.types.${g.gift_type}`)}{g.is_anonymous ? " 🕵️" : ""}</span>
            <small className="muted">{g.recipient_name ?? t("gifts.to_link")} · {t(`gifts.status.${g.status}`)}</small>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function CardCreator() {
  const { t } = useI18n();
  const toast = useToast();
  const [recipient, setRecipient] = useState("");
  const [text, setText] = useState(() => t("gifts.card_default"));
  const [template, setTemplate] = useState(TEMPLATES[0]);
  const [result, setResult] = useState<Greeting>();
  const [busy, setBusy] = useState(false);
  const create = async () => {
    setBusy(true);
    try {
      setResult(await api.post<Greeting>("/greetings", { recipient_name: recipient.trim(), text: text.trim(), template }));
      haptic("success");
    } catch (e) {
      toast((e as Error).message || t("app.error"), "error");
    } finally {
      setBusy(false);
    }
  };
  if (result)
    return (
      <Card className="result">
        <img className="card-image" src={imageUrl(result.image_url)} alt={result.recipient_name} />
        <p>{t("gifts.card_ready")}</p>
        <Button variant="ghost" onClick={() => setResult(undefined)}>💌 {t("gifts.card_create")}</Button>
      </Card>
    );
  return (
    <Card>
      <label className="field"><span>{t("gifts.card_recipient")}</span>
        <input value={recipient} maxLength={40} onChange={(e) => setRecipient(e.target.value)} />
      </label>
      <label className="field"><span>{t("gifts.card_text")}</span>
        <textarea rows={4} maxLength={400} value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      <span className="muted">{t("gifts.card_template")}</span>
      <div className="template-grid">
        {TEMPLATES.map((tp) => (
          <button key={tp} className={tp === template ? "template active" : "template"} style={{ background: TEMPLATE_BG[tp] }} onClick={() => setTemplate(tp)}>
            {t(`gifts.templates.${tp}`)}
          </button>
        ))}
      </div>
      <Button block disabled={busy || recipient.trim().length < 2 || text.trim().length < 3} onClick={create}>{busy ? t("app.loading") : t("gifts.card_create")}</Button>
    </Card>
  );
}

export function GiftsPage({ sub, setSub, claimToken, clearClaim }: { sub: string; setSub: (s: string) => void; claimToken: string | null; clearClaim: () => void }) {
  const { t } = useI18n();
  const value = (claimToken ? "received" : ["send", "received", "sent", "card"].includes(sub) ? sub : "send") as Sub;
  return (
    <div className="page">
      <Tabs<Sub> value={value} onChange={setSub} options={[
        { value: "send", label: `🎁 ${t("gifts.send")}` },
        { value: "received", label: `📥 ${t("gifts.received")}` },
        { value: "sent", label: `📤 ${t("gifts.sent")}` },
        { value: "card", label: `💌 ${t("gifts.card")}` },
      ]} />
      {value === "send" && <SendGift />}
      {value === "received" && <Received claimToken={claimToken} clearClaim={clearClaim} />}
      {value === "sent" && <Sent />}
      {value === "card" && <CardCreator />}
    </div>
  );
}
