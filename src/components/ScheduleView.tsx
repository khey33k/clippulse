import { useEffect, useState } from "react";
import {
  AlertCircle,
  Bell,
  CalendarClock,
  CheckCircle2,
  ExternalLink,
  Flame,
  Loader2,
  Plus,
  Send,
  Sparkles,
  Trash2,
  Webhook,
} from "lucide-react";
import {
  autoQueueClipsOnServer,
  deleteScheduledPostOnServer,
  fetchScheduleState,
  publishScheduledNowOnServer,
  scheduleClipOnServer,
  testPublishChannelsOnServer,
  updatePublishConfigOnServer,
  updateScheduledPostOnServer,
} from "@/lib/api";
import {
  ClipItem,
  PeakSlot,
  PublishConfig,
  ScheduledPost,
  TikTokPostMode,
} from "@/types/clip";

interface ScheduleViewProps {
  clips: ClipItem[];
  isBackendOnline: boolean;
  onScheduleCountChange: (count: number) => void;
  onNotify: (msg: string) => void;
}

function formatFrenchDateTime(iso: string): string {
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return new Intl.DateTimeFormat("fr-FR", {
      weekday: "short",
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    }).format(d);
  } catch {
    return iso;
  }
}

function toLocalInputValue(iso: string): string {
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    const pad = (n: number) => n.toString().padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
      d.getHours()
    )}:${pad(d.getMinutes())}`;
  } catch {
    return "";
  }
}

export function ScheduleView({
  clips,
  isBackendOnline,
  onScheduleCountChange,
  onNotify,
}: ScheduleViewProps) {
  const [items, setItems] = useState<ScheduledPost[]>([]);
  const [peaks, setPeaks] = useState<PeakSlot[]>([]);
  const [loading, setLoading] = useState(true);
  const [autoQueueing, setAutoQueueing] = useState(false);
  const [publishingId, setPublishingId] = useState<string | null>(null);
  const [selectedClipToAdd, setSelectedClipToAdd] = useState("");

  // Channel settings
  const [ntfyTopic, setNtfyTopic] = useState("");
  const [webhookUrl, setWebhookUrl] = useState("");
  const [publicBaseUrl, setPublicBaseUrl] = useState("");
  const [tiktokEnabled, setTiktokEnabled] = useState(false);
  const [tiktokPostMode, setTiktokPostMode] =
    useState<TikTokPostMode>("inbox_draft");
  const [tiktokTokenInput, setTiktokTokenInput] = useState("");
  const [tiktokTokenSet, setTiktokTokenSet] = useState(false);
  const [savingConfig, setSavingConfig] = useState(false);
  const [testingChannels, setTestingChannels] = useState(false);

  const loadQueueOnly = async () => {
    const state = await fetchScheduleState();
    if (state) {
      setItems(state.items);
      setPeaks(state.upcomingPeaks);
      onScheduleCountChange(
        state.items.filter((i) => i.status === "scheduled").length
      );
    }
  };

  const loadInitial = async () => {
    setLoading(true);
    const state = await fetchScheduleState();
    if (state) {
      setItems(state.items);
      setPeaks(state.upcomingPeaks);
      setNtfyTopic(state.config.ntfyTopic);
      setWebhookUrl(state.config.webhookUrl);
      setPublicBaseUrl(state.config.publicBaseUrl);
      setTiktokEnabled(state.config.tiktokEnabled);
      setTiktokPostMode(state.config.tiktokPostMode);
      setTiktokTokenSet(state.config.tiktokAccessTokenSet);
      onScheduleCountChange(
        state.items.filter((i) => i.status === "scheduled").length
      );
    }
    setLoading(false);
  };

  useEffect(() => {
    if (isBackendOnline) {
      loadInitial();
    } else {
      setLoading(false);
    }
  }, [isBackendOnline]);

  const queuedClipIds = new Set(
    items
      .filter((i) => i.status === "scheduled" || i.status === "publishing")
      .map((i) => i.clipId)
  );
  const availableClips = clips.filter(
    (c) => !c.isDemo && !queuedClipIds.has(c.id)
  );

  const handleAutoQueueAll = async () => {
    setAutoQueueing(true);
    try {
      await autoQueueClipsOnServer([]);
      await loadQueueOnly();
      onNotify("Tous tes clips disponibles ont été programmés à 1/jour aux pics TikTok !");
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Erreur de programmation");
    } finally {
      setAutoQueueing(false);
    }
  };

  const handleAddSingleClip = async () => {
    if (!selectedClipToAdd) return;
    try {
      const added = await scheduleClipOnServer(selectedClipToAdd);
      setSelectedClipToAdd("");
      await loadQueueOnly();
      onNotify(`Clip programmé : ${formatFrenchDateTime(added.scheduledAt)}`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Erreur");
    }
  };

  const handleReschedule = async (
    item: ScheduledPost,
    localDateTime: string
  ) => {
    if (!localDateTime || item.status === "published" || item.status === "publishing") {
      return;
    }
    if (localDateTime === toLocalInputValue(item.scheduledAt)) {
      return;
    }
    const parsed = new Date(localDateTime);
    if (Number.isNaN(parsed.getTime())) {
      onNotify("Date invalide");
      return;
    }
    try {
      await updateScheduledPostOnServer(item.id, parsed.toISOString());
      await loadQueueOnly();
      onNotify("Créneau mis à jour !");
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Impossible de modifier la date");
    }
  };

  const handlePublishNow = async (itemId: string) => {
    setPublishingId(itemId);
    try {
      const res = await publishScheduledNowOnServer(itemId);
      await loadQueueOnly();
      onNotify(
        res.status === "published"
          ? res.deliveryLog || "Publication envoyée !"
          : res.lastError || "Erreur lors de l'envoi"
      );
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Erreur");
    } finally {
      setPublishingId(null);
    }
  };

  const handleDelete = async (itemId: string) => {
    try {
      await deleteScheduledPostOnServer(itemId);
      await loadQueueOnly();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Erreur lors de la suppression");
    }
  };

  const handleSaveChannels = async (silent = false): Promise<boolean> => {
    setSavingConfig(true);
    try {
      const updated: PublishConfig = await updatePublishConfigOnServer({
        ntfyTopic,
        webhookUrl,
        publicBaseUrl,
        tiktokEnabled,
        tiktokPostMode,
        tiktokAccessToken: tiktokTokenInput.trim() ? tiktokTokenInput : undefined,
      });
      setTiktokTokenSet(updated.tiktokAccessTokenSet);
      setTiktokTokenInput("");
      if (!silent) {
        onNotify("Canaux de publication automatique enregistrés !");
      }
      return true;
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Erreur lors de la sauvegarde");
      return false;
    } finally {
      setSavingConfig(false);
    }
  };

  const handleTestChannels = async () => {
    setTestingChannels(true);
    try {
      const saved = await handleSaveChannels(true);
      if (!saved) return;
      const res = await testPublishChannelsOnServer();
      onNotify(res.message);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Erreur pendant le test");
    } finally {
      setTestingChannels(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-black tracking-tight text-white lg:text-2xl">
            Planning Auto • 1 Clip / Jour
          </h2>
          <p className="text-xs text-zinc-400 lg:text-sm">
            Programmation automatique aux meilleures heures de pic de vues
            TikTok (France).
          </p>
        </div>

        <button
          type="button"
          disabled={!isBackendOnline || autoQueueing || availableClips.length === 0}
          onClick={handleAutoQueueAll}
          className="btn-tiktok flex items-center gap-2 rounded-2xl px-4 py-2.5 text-xs font-extrabold text-white shadow-neonPink disabled:cursor-not-allowed disabled:opacity-40"
        >
          {autoQueueing ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Sparkles className="h-4 w-4" />
          )}
          Auto-remplir 1/jour ({availableClips.length} dispo)
        </button>
      </div>

      {/* 7-Day TikTok France Peak Times Strip */}
      {peaks.length > 0 && (
        <section className="studio-card rounded-3xl p-4">
          <div className="mb-3 flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-xs font-bold text-white">
              <Flame className="h-4 w-4 text-pulse-pink" />
              Meilleurs créneaux TikTok France (7 prochains jours)
            </span>
            <span className="text-[11px] text-zinc-400">Fuseau Europe/Paris</span>
          </div>
          <div className="no-scrollbar flex snap-x gap-2 overflow-x-auto pb-1 lg:grid lg:grid-cols-7 lg:overflow-visible">
            {peaks.map((slot) => (
              <div
                key={slot.date}
                className={`flex w-32 shrink-0 snap-start flex-col justify-between rounded-2xl border p-2.5 lg:w-auto ${
                  slot.occupied
                    ? "border-emerald-500/40 bg-emerald-500/10"
                    : "border-white/10 bg-black/40"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-bold text-white">
                    {slot.peakLabel.split("•")[0].trim()}
                  </span>
                  <span
                    className={`h-2 w-2 rounded-full ${
                      slot.occupied ? "bg-emerald-400" : "bg-zinc-600"
                    }`}
                  />
                </div>
                <p className="mt-1 text-base font-black tabular-nums text-pulse-cyan">
                  {slot.timeLabel}
                </p>
                <div className="mt-1 flex items-center justify-between text-[10px]">
                  <span className="text-zinc-400">
                    {slot.occupied ? "Programmé" : "Libre"}
                  </span>
                  <span className="font-bold text-amber-300">
                    Pic {slot.peakScore}%
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Main 2-Column Layout: Queue Left (7 cols) + Auto-Publish Channels Right (5 cols) */}
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
        {/* LEFT: Scheduled Queue */}
        <div className="space-y-4 lg:col-span-7">
          {/* Manual Add Clip Bar */}
          <div className="studio-card flex flex-col gap-2 rounded-3xl p-4 sm:flex-row sm:items-center">
            <select
              value={selectedClipToAdd}
              onChange={(e) => setSelectedClipToAdd(e.target.value)}
              className="w-full flex-1 rounded-xl border border-white/10 bg-black/55 px-3 py-2.5 text-xs text-white focus:border-pulse-cyan focus:outline-none"
            >
              <option value="">
                {availableClips.length > 0
                  ? "Choisir un clip à ajouter au prochain pic libre..."
                  : "Tous tes clips sont déjà programmés (ou génère-en de nouveaux)"}
              </option>
              {availableClips.map((c) => (
                <option key={c.id} value={c.id}>
                  [{c.viralScore}/100] {c.title} ({Math.round(c.duration)}s)
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!selectedClipToAdd}
              onClick={handleAddSingleClip}
              className="flex shrink-0 items-center justify-center gap-1.5 rounded-xl bg-white px-4 py-2.5 text-xs font-extrabold text-black transition hover:bg-zinc-200 disabled:opacity-40"
            >
              <Plus className="h-3.5 w-3.5" />
              Ajouter au pic
            </button>
          </div>

          {loading ? (
            <div className="flex justify-center py-12">
              <Loader2 className="h-6 w-6 animate-spin text-pulse-cyan" />
            </div>
          ) : items.length === 0 ? (
            <div className="studio-card rounded-3xl border-dashed p-10 text-center">
              <CalendarClock className="mx-auto h-10 w-10 text-pulse-cyan/70" />
              <h3 className="mt-3 text-sm font-bold text-white">
                Aucune vidéo programmée pour l&apos;instant
              </h3>
              <p className="mt-1 text-xs text-zinc-400">
                Clique sur <strong>Auto-remplir 1/jour</strong> ci-dessus ou sur
                le bouton <strong>Calendrier</strong> dans <strong>Mes Clips</strong>{" "}
                pour planifier ta semaine automatiquement.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {items.map((item) => (
                <article
                  key={item.id}
                  className="studio-card flex flex-col gap-3 rounded-3xl p-4 sm:flex-row sm:items-center"
                >
                  <img
                    src={item.clipThumbnail}
                    alt={item.clipTitle}
                    className="aspect-[9/16] w-16 shrink-0 rounded-xl object-cover ring-1 ring-white/10"
                  />

                  <div className="min-w-0 flex-1 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      {item.status === "published" ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-[10px] font-bold text-emerald-300">
                          <CheckCircle2 className="h-3 w-3" /> Publié
                        </span>
                      ) : item.status === "publishing" ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/20 px-2.5 py-0.5 text-[10px] font-bold text-amber-300">
                          <Loader2 className="h-3 w-3 animate-spin" /> Envoi en cours...
                        </span>
                      ) : item.status === "failed" ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-red-500/20 px-2.5 py-0.5 text-[10px] font-bold text-red-300">
                          <AlertCircle className="h-3 w-3" /> Erreur
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full bg-pulse-cyan/15 px-2.5 py-0.5 text-[10px] font-bold text-pulse-cyan">
                          <CalendarClock className="h-3 w-3" /> Programmé • Pic{" "}
                          {item.peakScore}%
                        </span>
                      )}
                      <span className="text-[11px] font-semibold text-zinc-300">
                        {formatFrenchDateTime(item.scheduledAt)}
                      </span>
                    </div>

                    <h4 className="truncate text-sm font-bold text-white">
                      {item.clipTitle}
                    </h4>

                    {item.deliveryLog && (
                      <p className="text-[11px] text-emerald-300/90">
                        {item.deliveryLog}
                      </p>
                    )}
                    {item.lastError && (
                      <p className="text-[11px] text-red-300">{item.lastError}</p>
                    )}

                    {/* Inline Date/Time Picker */}
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <input
                        key={`${item.id}-${item.scheduledAt}`}
                        type="datetime-local"
                        disabled={item.status === "published" || item.status === "publishing"}
                        defaultValue={toLocalInputValue(item.scheduledAt)}
                        onBlur={(e) =>
                          handleReschedule(item, e.target.value)
                        }
                        className="rounded-xl border border-white/10 bg-black/50 px-2.5 py-1.5 text-[11px] text-zinc-200 focus:border-pulse-cyan focus:outline-none disabled:cursor-not-allowed disabled:opacity-45"
                      />

                      <button
                        type="button"
                        disabled={publishingId === item.id}
                        onClick={() => handlePublishNow(item.id)}
                        className="flex items-center gap-1 rounded-xl bg-pulse-pink/20 px-3 py-1.5 text-[11px] font-bold text-pulse-pink transition hover:bg-pulse-pink hover:text-white disabled:opacity-50"
                      >
                        {publishingId === item.id ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <Send className="h-3 w-3" />
                        )}
                        Poster maintenant
                      </button>

                      <button
                        type="button"
                        aria-label="Retirer du planning"
                        onClick={() => handleDelete(item.id)}
                        className="rounded-xl p-1.5 text-zinc-500 hover:bg-white/10 hover:text-red-400"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>

        {/* RIGHT: Auto-Publish Channels (iPhone Alert + Webhook + TikTok Official API) */}
        <aside className="space-y-4 lg:col-span-5">
          <section className="studio-card space-y-4 rounded-3xl p-5">
            <div>
              <h3 className="text-sm font-black text-white">
                Canaux de publication automatique
              </h3>
              <p className="mt-0.5 text-[11px] text-zinc-400">
                Active un ou plusieurs canaux. À l&apos;heure exacte du pic, le
                scheduler envoie ta vidéo automatiquement.
              </p>
            </div>

            {/* 1. iPhone Instant Push (ntfy.sh - 0€) */}
            <div className="space-y-2 rounded-2xl border border-pulse-cyan/25 bg-pulse-cyan/[0.05] p-3.5">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-xs font-bold text-white">
                  <Bell className="h-3.5 w-3.5 text-pulse-cyan" />
                  Alerte iPhone 18 Pro (0 € immédiat)
                </span>
                <span className="rounded-full bg-pulse-cyan/20 px-2 py-0.5 text-[9px] font-bold text-pulse-cyan">
                  ntfy.sh
                </span>
              </div>
              <input
                type="text"
                value={ntfyTopic}
                onChange={(e) => setNtfyTopic(e.target.value)}
                placeholder="Ex : clip-rd-alertes-perso"
                className="w-full rounded-xl border border-white/10 bg-black/55 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
              />
              <p className="text-[10px] leading-relaxed text-zinc-400">
                Installe l&apos;app gratuite <strong>ntfy</strong> sur ton iPhone
                et abonne-toi au même nom pour recevoir la vidéo + légende à la
                minute exacte du pic.
              </p>
            </div>

            {/* 2. Webhook (Make / Zapier / Buffer / Discord) */}
            <div className="space-y-2 rounded-2xl border border-white/10 bg-black/35 p-3.5">
              <span className="flex items-center gap-1.5 text-xs font-bold text-white">
                <Webhook className="h-3.5 w-3.5 text-pulse-violet" />
                Webhook Auto-Post (Make / Zapier / Discord)
              </span>
              <input
                type="url"
                value={webhookUrl}
                onChange={(e) => setWebhookUrl(e.target.value)}
                placeholder="https://hook.eu2.make.com/... ou Discord Webhook"
                className="w-full rounded-xl border border-white/10 bg-black/55 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
              />
              <input
                type="url"
                value={publicBaseUrl}
                onChange={(e) => setPublicBaseUrl(e.target.value)}
                placeholder="URL publique backend (ex: https://ton-api.up.railway.app)"
                className="w-full rounded-xl border border-white/10 bg-black/55 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
              />
            </div>

            {/* 3. Official TikTok Content Posting API */}
            <div className="space-y-2.5 rounded-2xl border border-pulse-pink/25 bg-pulse-pink/[0.05] p-3.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold text-white">
                  API Officielle TikTok
                </span>
                <button
                  type="button"
                  onClick={() => setTiktokEnabled((v) => !v)}
                  className={`flex h-5 w-9 items-center rounded-full p-0.5 transition ${
                    tiktokEnabled
                      ? "justify-end bg-pulse-pink"
                      : "justify-start bg-zinc-700"
                  }`}
                >
                  <div className="h-4 w-4 rounded-full bg-white shadow" />
                </button>
              </div>

              <div className="grid grid-cols-2 gap-1.5">
                <button
                  type="button"
                  onClick={() => setTiktokPostMode("inbox_draft")}
                  className={`rounded-xl py-1.5 text-[11px] font-bold ${
                    tiktokPostMode === "inbox_draft"
                      ? "bg-white text-black"
                      : "bg-white/10 text-zinc-400"
                  }`}
                >
                  Brouillons TikTok
                </button>
                <button
                  type="button"
                  onClick={() => setTiktokPostMode("direct_post")}
                  className={`rounded-xl py-1.5 text-[11px] font-bold ${
                    tiktokPostMode === "direct_post"
                      ? "bg-pulse-pink text-white"
                      : "bg-white/10 text-zinc-400"
                  }`}
                >
                  Direct Post Public
                </button>
              </div>

              <input
                type="password"
                value={tiktokTokenInput}
                onChange={(e) => setTiktokTokenInput(e.target.value)}
                placeholder={
                  tiktokTokenSet
                    ? "Token OAuth TikTok configuré (coller pour remplacer)"
                    : "Token OAuth TikTok (Content Posting API)"
                }
                className="w-full rounded-xl border border-white/10 bg-black/55 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-pink focus:outline-none"
              />

              <a
                href="https://developers.tiktok.com/"
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-[10px] font-semibold text-pulse-cyan hover:underline"
              >
                Créer ton app gratuite sur TikTok Developers
                <ExternalLink className="h-3 w-3" />
              </a>

              {/* Ready-to-copy URLs for TikTok Developers form */}
              <div className="mt-2 space-y-1.5 rounded-xl border border-white/10 bg-black/45 p-2.5 text-[10px] text-zinc-300">
                <p className="font-bold text-white">
                  URLs légales déjà intégrées dans ClipPulse :
                </p>
                <p className="truncate">
                  <span className="text-zinc-500">Web URL :</span>{" "}
                  <code className="text-pulse-cyan">{window.location.origin}</code>
                </p>
                <p className="truncate">
                  <span className="text-zinc-500">Terms :</span>{" "}
                  <code className="text-pulse-cyan">
                    {window.location.origin}/terms
                  </code>
                </p>
                <p className="truncate">
                  <span className="text-zinc-500">Privacy :</span>{" "}
                  <code className="text-pulse-cyan">
                    {window.location.origin}/privacy
                  </code>
                </p>
                <p className="truncate">
                  <span className="text-zinc-500">Callback OAuth :</span>{" "}
                  <code className="text-pulse-cyan">
                    {window.location.origin}/auth/tiktok/callback
                  </code>
                </p>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 pt-1">
              <button
                type="button"
                disabled={savingConfig || !isBackendOnline}
                onClick={() => handleSaveChannels(false)}
                className="rounded-xl bg-white py-2.5 text-xs font-extrabold text-black transition hover:bg-zinc-200 disabled:opacity-40"
              >
                {savingConfig ? "Sauvegarde..." : "Enregistrer"}
              </button>
              <button
                type="button"
                disabled={testingChannels || !isBackendOnline}
                onClick={handleTestChannels}
                className="rounded-xl border border-pulse-cyan/40 bg-pulse-cyan/15 py-2.5 text-xs font-bold text-pulse-cyan transition hover:bg-pulse-cyan/25 disabled:opacity-40"
              >
                {testingChannels ? "Envoi..." : "Tester l'alerte"}
              </button>
            </div>
          </section>
        </aside>
      </div>
    </div>
  );
}
