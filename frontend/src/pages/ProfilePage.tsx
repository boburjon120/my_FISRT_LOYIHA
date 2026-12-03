import { useState } from "react";
import { ShareBox } from "../components/ShareBox";
import { Button, Card, Loader, SectionTitle } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { LANGUAGES, useI18n } from "../hooks/useI18n";
import { useToast } from "../hooks/useToast";
import { api, type AdminStats, type Profile } from "../services/api";
import { confirmDialog, tg } from "../services/telegram";

const STATS = ["tree_messages", "quizzes_created", "quizzes_taken", "gifts_received", "gifts_sent", "greetings_sent", "referrals"] as const;

function AdminPanel() {
  const { t } = useI18n();
  const { data, loading } = useAsync(() => api.get<AdminStats>("/admin/stats"), []);
  return (
    <Card>
      <SectionTitle>🛡 {t("profile.admin")}</SectionTitle>
      {loading || !data ? <Loader /> : (
        <div className="stat-grid">
          {Object.entries(data).map(([k, v]) => (<div key={k}><strong>{v}</strong><small>{t(`profile.admin_labels.${k}`)}</small></div>))}
        </div>
      )}
    </Card>
  );
}

export function ProfilePage({ profile, onChange, onLanguage }: { profile: Profile; onChange: (p: Profile) => void; onLanguage: (l: string) => void }) {
  const { t, lang } = useI18n();
  const toast = useToast();
  const [name, setName] = useState(profile.display_name ?? profile.name);
  const [busy, setBusy] = useState(false);

  const saveName = async () => {
    setBusy(true);
    try {
      onChange(await api.patch<Profile>("/me", { display_name: name.trim() }));
      toast(t("profile.saved"));
    } catch (e) {
      toast((e as Error).message || t("app.error"), "error");
    } finally {
      setBusy(false);
    }
  };
  const remove = async () => {
    if (!(await confirmDialog(t("profile.delete_confirm")))) return;
    await api.del("/me");
    toast(t("profile.deleted"));
    setTimeout(() => (tg ? tg.close() : window.location.reload()), 1200);
  };

  return (
    <div className="page">
      <Card className="profile-head">
        <div className="avatar large">{profile.name.slice(0, 1).toUpperCase()}</div>
        <div>
          <h2>{profile.name}</h2>
          {profile.username && <small className="muted">@{profile.username}</small>}
          <small className="muted block">{t("profile.member_since", { date: new Date(profile.created_at).toLocaleDateString(lang) })}</small>
        </div>
      </Card>

      <Card>
        <label className="field"><span>{t("profile.display_name")}</span>
          <div className="row">
            <input value={name} maxLength={64} onChange={(e) => setName(e.target.value)} />
            <Button disabled={busy || name.trim().length < 2} onClick={saveName}>{t("app.save")}</Button>
          </div>
        </label>
        <span className="muted">{t("profile.language")}</span>
        <div className="lang-chips wide">
          {LANGUAGES.map((l) => (<button key={l.code} className={l.code === lang ? "chip active" : "chip"} onClick={() => onLanguage(l.code)}>{l.label}</button>))}
        </div>
      </Card>

      <Card>
        <SectionTitle>📊 {t("profile.stats")}</SectionTitle>
        <div className="stat-grid">
          {STATS.map((s) => (<div key={s}><strong>{profile[s]}</strong><small>{t(`profile.${s}`)}</small></div>))}
        </div>
      </Card>

      <Card>
        <SectionTitle>🏅 {t("profile.achievements")}</SectionTitle>
        {profile.achievements.length ? (
          <div className="badges">{profile.achievements.map((a) => (<span key={a} className="badge">{t(`profile.badges.${a}`)}</span>))}</div>
        ) : <p className="muted">{t("profile.no_achievements")}</p>}
      </Card>

      <Card>
        <SectionTitle>👥 {t("profile.invite")}</SectionTitle>
        <p className="muted">{t("profile.invite_desc")}</p>
        <ShareBox link={profile.referral_link} text={t("profile.invite_text")} />
      </Card>

      {profile.is_admin && <AdminPanel />}

      <Card>
        <SectionTitle>🔒 {t("profile.privacy")}</SectionTitle>
        <Button variant="danger" block onClick={remove}>🗑 {t("profile.delete")}</Button>
      </Card>
    </div>
  );
}
