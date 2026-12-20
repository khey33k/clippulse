import { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  CloudUpload,
  Cpu,
  ExternalLink,
  Eye,
  EyeOff,
  FolderOpen,
  Globe,
  HardDrive,
  KeyRound,
  Music2,
  RefreshCw,
  Server,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Trash2,
  Upload,
  Video,
  WifiOff,
} from "lucide-react";
import {
  checkBackendHealth,
  cleanupStorage,
  connectGoogleDriveQuick,
  deleteCustomMusicFile,
  deleteYoutubeCookiesFile,
  disconnectGoogleDriveQuick,
  fetchCustomMusicSlots,
  fetchDriveConfig,
  fetchRetentionStatus,
  fetchStorageStats,
  getApiBaseUrl,
  getApiToken,
  saveAiApiKey,
  saveDriveConfig,
  saveYoutubeCookiesBrowser,
  setApiBaseUrl,
  setApiToken,
  startDriveOAuth,
  uploadCustomMusicFile,
  uploadRetentionVideoFile,
  uploadYoutubeCookiesFile,
} from "@/lib/api";
import {
  BackendHealth,
  CustomMusicSlot,
  DriveExportConfig,
  StorageStats,
} from "@/types/clip";

interface SettingsViewProps {
  health: BackendHealth;
  onHealthUpdated: (next: BackendHealth) => void;
  onClipsChanged?: () => void;
}

type StatusBanner = { type: "success" | "error"; text: string } | null;

export function SettingsView({
  health,
  onHealthUpdated,
  onClipsChanged,
}: SettingsViewProps) {
  const [urlInput, setUrlInput] = useState(getApiBaseUrl());
  const [tokenInput, setTokenInput] = useState(getApiToken());
  const [testing, setTesting] = useState(false);
  const [savedMsg, setSavedMsg] = useState<StatusBanner>(null);

  const [aiProviderChoice, setAiProviderChoice] = useState<
    "gemini" | "openai" | "huggingface"
  >("gemini");
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [savingKey, setSavingKey] = useState(false);
  const [keyStatusMsg, setKeyStatusMsg] = useState<StatusBanner>(null);

  const [storageStats, setStorageStats] = useState<StorageStats | null>(null);
  const [cleaning, setCleaning] = useState(false);
  const [cleanMsg, setCleanMsg] = useState<StatusBanner>(null);

  // V3.0: YouTube official browser cookies, custom MP3 tracks, custom retention gameplay MP4
  const [ytBrowser, setYtBrowser] = useState(health.youtubeCookiesBrowser || "");
  const [ytBrowserMsg, setYtBrowserMsg] = useState<StatusBanner>(null);
  const [customTracks, setCustomTracks] = useState<CustomMusicSlot[]>([]);
  const [musicUploadMsg, setMusicUploadMsg] = useState<StatusBanner>(null);
  const [retentionInfo, setRetentionInfo] = useState<{
    hasCustomFile: boolean;
    customSizeMb: number;
  } | null>(null);
  const [retentionMsg, setRetentionMsg] = useState<StatusBanner>(null);

  // V3.5: Google Drive folder & OAuth export configuration
  const [driveCfg, setDriveCfg] = useState<DriveExportConfig | null>(null);
  const [driveFolderName, setDriveFolderName] = useState("clip.rd54");
  const [driveFolderIdInput, setDriveFolderIdInput] = useState("");
  const [driveLocalDirInput, setDriveLocalDirInput] = useState("");
  const [driveClientId, setDriveClientId] = useState("");
  const [driveClientSecret, setDriveClientSecret] = useState("");
  const [savingDrive, setSavingDrive] = useState(false);
  const [connectingQuickDrive, setConnectingQuickDrive] = useState(false);
  const [driveMsg, setDriveMsg] = useState<StatusBanner>(null);

  const loadStorage = async () => {
    const [st, tr, ret, drv] = await Promise.all([
      fetchStorageStats(),
      fetchCustomMusicSlots(),
      fetchRetentionStatus(),
      fetchDriveConfig(),
    ]);
    if (st) setStorageStats(st);
    setCustomTracks(tr);
    if (ret) setRetentionInfo(ret);
    if (drv) {
      setDriveCfg(drv);
      setDriveFolderName(drv.folderName || "clip.rd54");
      setDriveFolderIdInput(drv.driveFolderId || "");
      setDriveLocalDirInput(drv.localSyncDir || drv.effectiveLocalDir || "");
    }
  };

  useEffect(() => {
    setYtBrowser(health.youtubeCookiesBrowser || "");
    if (health.status === "ok") {
      loadStorage();
    }
  }, [health.status, health.youtubeCookiesBrowser]);

  const handleSelectYtBrowser = async (b: string) => {
    setYtBrowser(b);
    setYtBrowserMsg(null);
    try {
      const next = await saveYoutubeCookiesBrowser(b);
      onHealthUpdated(next);
      setYtBrowserMsg({
        type: "success",
        text: b
          ? `✓ Session YouTube configurée via ${b.toUpperCase()} !`
          : "✓ Session navigateur désactivée (mode anonyme).",
      });
    } catch (e) {
      setYtBrowserMsg({
        type: "error",
        text: e instanceof Error ? e.message : "Erreur de sauvegarde",
      });
    }
  };

  const handleUploadCookiesTxt = async (file?: File) => {
    if (!file) return;
    setYtBrowserMsg(null);
    try {
      const next = await uploadYoutubeCookiesFile(file);
      onHealthUpdated(next);
      setYtBrowser("");
      setYtBrowserMsg({
        type: "success",
        text: "✓ Fichier cookies.txt YouTube activé (valable sur toutes les vidéos) !",
      });
    } catch (e) {
      setYtBrowserMsg({
        type: "error",
        text: e instanceof Error ? e.message : "Erreur d'import cookies.txt",
      });
    }
  };

  const handleDeleteCookiesTxt = async () => {
    setYtBrowserMsg(null);
    try {
      const next = await deleteYoutubeCookiesFile();
      onHealthUpdated(next);
      setYtBrowserMsg({ type: "success", text: "Fichier cookies.txt supprimé." });
    } catch (e) {
      setYtBrowserMsg({
        type: "error",
        text: e instanceof Error ? e.message : "Erreur de suppression cookies.txt",
      });
    }
  };

  const handleUploadMusic = async (preset: string, file?: File) => {
    if (!file) return;
    setMusicUploadMsg(null);
    try {
      const tracks = await uploadCustomMusicFile(preset, file);
      setCustomTracks(tracks);
      setMusicUploadMsg({
        type: "success",
        text: `✓ Musique « ${file.name} » importée sur ${preset} !`,
      });
    } catch (e) {
      setMusicUploadMsg({
        type: "error",
        text: e instanceof Error ? e.message : "Erreur d'import audio",
      });
    }
  };

  const handleDeleteMusic = async (preset: string) => {
    setMusicUploadMsg(null);
    try {
      const tracks = await deleteCustomMusicFile(preset);
      setCustomTracks(tracks);
      setMusicUploadMsg({
        type: "success",
        text: `Son personnalisé retiré (${preset} revient au beat intégré).`,
      });
    } catch (e) {
      setMusicUploadMsg({
        type: "error",
        text: e instanceof Error ? e.message : "Erreur lors de la suppression",
      });
    }
  };

  const handleUploadRetention = async (file?: File) => {
    if (!file) return;
    setRetentionMsg({ type: "success", text: "Import en cours..." });
    try {
      const st = await uploadRetentionVideoFile(file);
      setRetentionInfo(st);
      setRetentionMsg({
        type: "success",
        text: `✓ Vidéo gameplay « ${file.name} » enregistrée (${st.customSizeMb} Mo) !`,
      });
    } catch (e) {
      setRetentionMsg({
        type: "error",
        text: e instanceof Error ? e.message : "Erreur d'import vidéo",
      });
    }
  };

  const handleCleanup = async (target: "cache" | "old_clips") => {
    setCleaning(true);
    setCleanMsg(null);
    try {
      const res = await cleanupStorage(target);
      setStorageStats(res.stats);
      if (target === "old_clips") {
        onClipsChanged?.();
      }
      setCleanMsg({
        type: "success",
        text: `✓ ${res.freedMb.toFixed(0)} Mo libérés ! Espace libre sur ton Mac : ${res.stats.diskFreeGb} Go.`,
      });
    } catch (e) {
      setCleanMsg({
        type: "error",
        text: e instanceof Error ? e.message : "Erreur pendant le nettoyage",
      });
    } finally {
      setCleaning(false);
    }
  };

  const handleSaveAndTest = async () => {
    setTesting(true);
    setSavedMsg(null);
    setApiBaseUrl(urlInput);
    setApiToken(tokenInput);
    const next = await checkBackendHealth(urlInput);
    onHealthUpdated(next);
    if (next.status === "ok") {
      await loadStorage();
    }
    setTesting(false);
    setSavedMsg(
      next.status === "ok"
        ? {
            type: "success",
            text: "Connexion réussie ! Moteur vidéo FFmpeg + mixeur musique prêts.",
          }
        : urlInput.trim()
        ? {
            type: "error",
            text: "Serveur injoignable. Vérifie l'URL et que le backend tourne.",
          }
        : { type: "success", text: "URL effacée : Mode Démo réactivé." }
    );
  };

  const handleSaveApiKey = async () => {
    if (!apiKeyInput.trim()) return;
    setSavingKey(true);
    setKeyStatusMsg(null);
    try {
      const updatedHealth = await saveAiApiKey(aiProviderChoice, apiKeyInput);
      onHealthUpdated(updatedHealth);
      setApiKeyInput("");
      setKeyStatusMsg({
        type: "success",
        text: `Clé enregistrée ! Moteur IA actif : ${updatedHealth.aiProvider}`,
      });
    } catch (err) {
      setKeyStatusMsg({
        type: "error",
        text:
          err instanceof Error
            ? err.message
            : "Erreur : vérifie que le serveur backend est bien en ligne.",
      });
    } finally {
      setSavingKey(false);
    }
  };

  const handleSaveDrive = async (overrides?: {
    localSyncDir?: string;
    clearGoogleTokens?: boolean;
  }) => {
    setSavingDrive(true);
    setDriveMsg(null);
    try {
      const next = await saveDriveConfig({
        folderName: driveFolderName,
        driveFolderId: driveFolderIdInput,
        localSyncDir:
          overrides?.localSyncDir !== undefined
            ? overrides.localSyncDir
            : driveLocalDirInput,
        googleClientId: driveClientId.trim() || undefined,
        googleClientSecret: driveClientSecret.trim() || undefined,
        clearGoogleTokens: overrides?.clearGoogleTokens,
      });
      setDriveCfg(next);
      setDriveFolderName(next.folderName);
      setDriveFolderIdInput(next.driveFolderId);
      setDriveLocalDirInput(next.localSyncDir || next.effectiveLocalDir);
      setDriveClientId("");
      setDriveClientSecret("");
      setDriveMsg({
        type: "success",
        text: next.ready
          ? `✓ Export Drive actif (${next.activeMode === "google_api" ? "API Google Drive" : "Dossier synchronisé Mac"}) → ${next.folderName}`
          : "Configuration enregistrée. Choisis un dossier synchronisé (Google Drive / iCloud) ou connecte l'API Google Drive.",
      });
    } catch (err) {
      setDriveMsg({
        type: "error",
        text:
          err instanceof Error
            ? err.message
            : "Impossible d'enregistrer la configuration Google Drive.",
      });
    } finally {
      setSavingDrive(false);
    }
  };

  const handleConnectQuickDrive = async () => {
    setConnectingQuickDrive(true);
    setDriveMsg(null);
    try {
      const { authUrl } = await connectGoogleDriveQuick();
      if (authUrl) {
        window.open(authUrl, "_blank", "noopener,noreferrer");
        setDriveMsg({
          type: "success",
          text: "Onglet Google ouvert ! Connecte-toi et clique sur Autoriser — le statut passe au vert automatiquement.",
        });
        // Poll up to 45s for completion
        for (let i = 0; i < 15; i++) {
          await new Promise((r) => window.setTimeout(r, 3000));
          const fresh = await fetchDriveConfig();
          if (fresh && fresh.ready) {
            setDriveCfg(fresh);
            setDriveMsg({
              type: "success",
              text: `✓ Google Drive connecté (${fresh.rcloneRemote || "API"}) ! Le bouton « Envoyer dans Drive » dans Mes Clips est actif.`,
            });
            break;
          }
        }
      }
    } catch (err) {
      setDriveMsg({
        type: "error",
        text:
          err instanceof Error
            ? err.message
            : "Impossible de démarrer la connexion Google Drive.",
      });
    } finally {
      setConnectingQuickDrive(false);
    }
  };

  const handleDisconnectQuickDrive = async () => {
    try {
      const next = await disconnectGoogleDriveQuick();
      setDriveCfg(next);
      setDriveMsg({ type: "success", text: "Compte Google Drive déconnecté." });
    } catch (err) {
      setDriveMsg({
        type: "error",
        text: err instanceof Error ? err.message : "Erreur de déconnexion.",
      });
    }
  };

  const handleConnectGoogleDriveOAuth = async () => {
    setDriveMsg(null);
    try {
      if (driveClientId.trim() || driveClientSecret.trim()) {
        await handleSaveDrive();
      }
      const { authUrl } = await startDriveOAuth();
      if (authUrl) {
        window.open(authUrl, "_blank", "noopener,noreferrer");
        setDriveMsg({
          type: "success",
          text: "Fenêtre de connexion Google ouverte ! Valide l'accès puis clique sur Enregistrer pour actualiser le statut.",
        });
      }
    } catch (err) {
      setDriveMsg({
        type: "error",
        text:
          err instanceof Error
            ? err.message
            : "Impossible de démarrer la connexion Google Drive.",
      });
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-black tracking-tight text-white lg:text-2xl">
          Moteur Vidéo &amp; Clé IA
        </h2>
        <p className="text-xs text-zinc-400 lg:text-sm">
          Colle ta clé API gratuite Gemini ici en 1 clic, sans toucher au code.
        </p>
      </div>

      {/* NEW: Direct API Key Configuration Card */}
      <section className="studio-card rounded-3xl border-pulse-cyan/25 bg-gradient-to-br from-pulse-cyan/[0.08] via-[#11111B] to-pulse-violet/[0.08] p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-pulse-cyan/15 text-pulse-cyan ring-1 ring-pulse-cyan/30">
              <KeyRound className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white">
                Clé API IA (détection des meilleures scènes)
              </h3>
              <p className="text-xs text-zinc-400">
                Actuellement actif :{" "}
                <span className="font-bold text-pulse-cyan">
                  {health.aiProvider}
                </span>
              </p>
            </div>
          </div>

          <a
            href={
              aiProviderChoice === "huggingface"
                ? "https://huggingface.co/settings/tokens"
                : "https://aistudio.google.com/apikey"
            }
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-full border border-pulse-cyan/35 bg-pulse-cyan/10 px-3 py-1.5 text-[11px] font-bold text-pulse-cyan transition hover:bg-pulse-cyan/20"
          >
            {aiProviderChoice === "huggingface"
              ? "Token gratuit HuggingFace (Images FLUX)"
              : "Obtenir une clé Gemini gratuite"}
            <ExternalLink className="h-3 w-3" />
          </a>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-12">
          {/* Provider Switcher */}
          <div className="flex rounded-2xl border border-white/10 bg-black/45 p-1 md:col-span-5">
            <button
              type="button"
              onClick={() => setAiProviderChoice("gemini")}
              className={`flex-1 rounded-xl py-2 text-[11px] font-bold transition ${
                aiProviderChoice === "gemini"
                  ? "bg-pulse-cyan text-black shadow"
                  : "text-zinc-400 hover:text-white"
              }`}
            >
              Gemini (IA)
            </button>
            <button
              type="button"
              onClick={() => setAiProviderChoice("huggingface")}
              className={`flex-1 rounded-xl py-2 text-[11px] font-bold transition ${
                aiProviderChoice === "huggingface"
                  ? "bg-amber-400 text-black shadow"
                  : "text-zinc-400 hover:text-white"
              }`}
            >
              FLUX (Images)
            </button>
            <button
              type="button"
              onClick={() => setAiProviderChoice("openai")}
              className={`flex-1 rounded-xl py-2 text-[11px] font-bold transition ${
                aiProviderChoice === "openai"
                  ? "bg-white text-black shadow"
                  : "text-zinc-400 hover:text-white"
              }`}
            >
              OpenAI
            </button>
          </div>

          {/* Masked API Key Input */}
          <div className="flex items-center gap-2 rounded-2xl border border-white/10 bg-black/50 px-3 md:col-span-4 focus-within:border-pulse-cyan">
            <input
              type={showKey ? "text" : "password"}
              value={apiKeyInput}
              onChange={(e) => setApiKeyInput(e.target.value)}
              placeholder={
                aiProviderChoice === "gemini"
                  ? "Colle ta clé AIzaSy..."
                  : aiProviderChoice === "huggingface"
                  ? "Colle ton token hf_..."
                  : "Colle ta clé sk-..."
              }
              className="w-full bg-transparent py-2.5 text-xs text-white placeholder:text-zinc-500 focus:outline-none"
            />
            <button
              type="button"
              aria-label="Afficher ou masquer la clé"
              onClick={() => setShowKey((s) => !s)}
              className="text-zinc-400 hover:text-white"
            >
              {showKey ? (
                <EyeOff className="h-4 w-4" />
              ) : (
                <Eye className="h-4 w-4" />
              )}
            </button>
          </div>

          {/* Save Button */}
          <button
            type="button"
            disabled={savingKey || health.status !== "ok" || !apiKeyInput.trim()}
            onClick={handleSaveApiKey}
            className="btn-tiktok flex items-center justify-center gap-1.5 rounded-2xl px-4 py-2.5 text-xs font-extrabold text-white shadow-neonPink disabled:cursor-not-allowed disabled:opacity-40 md:col-span-3"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {savingKey ? "Activation..." : "Activer la clé"}
          </button>
        </div>

        {keyStatusMsg && (
          <p
            className={`mt-3 flex items-center gap-1.5 text-xs font-semibold ${
              keyStatusMsg.type === "error" ? "text-red-400" : "text-emerald-300"
            }`}
          >
            {keyStatusMsg.type === "error" ? (
              <AlertCircle className="h-4 w-4 shrink-0" />
            ) : (
              <CheckCircle2 className="h-4 w-4 shrink-0" />
            )}
            {keyStatusMsg.text}
          </p>
        )}

        <p className="mt-3 text-[11px] text-zinc-400">
          Sauvegardée uniquement en local dans{" "}
          <code className="text-zinc-200">backend/.env</code> (ignorée par Git).
          Activation immédiate sans redémarrer.
        </p>
      </section>

      {/* Mac Storage Health & 1-Click Cache Cleanup */}
      {health.status === "ok" && storageStats && (
        <section className="studio-card rounded-3xl p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div
                className={`flex h-11 w-11 items-center justify-center rounded-2xl ${
                  storageStats.diskFreeGb < 8
                    ? "bg-amber-500/20 text-amber-300"
                    : "bg-pulse-cyan/15 text-pulse-cyan"
                }`}
              >
                <HardDrive className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-black text-white">
                  Stockage &amp; Nettoyage Mac
                </h3>
                <p className="text-xs text-zinc-400">
                  Espace libre disque :{" "}
                  <strong
                    className={
                      storageStats.diskFreeGb < 8
                        ? "text-amber-300"
                        : "text-emerald-300"
                    }
                  >
                    {storageStats.diskFreeGb} Go
                  </strong>{" "}
                  • Utilisé par ClipPulse : {storageStats.totalAppMb.toFixed(0)} Mo
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={cleaning}
                onClick={() => handleCleanup("cache")}
                className="flex items-center gap-1.5 rounded-xl border border-pulse-cyan/35 bg-pulse-cyan/15 px-3 py-2 text-xs font-bold text-pulse-cyan transition hover:bg-pulse-cyan/25 disabled:opacity-50"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Vider le cache YouTube ({storageStats.cacheMb.toFixed(0)} Mo)
              </button>
              <button
                type="button"
                disabled={cleaning}
                onClick={() => handleCleanup("old_clips")}
                className="flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-xs font-bold text-zinc-200 transition hover:bg-white/10 disabled:opacity-50"
              >
                <Trash2 className="h-3.5 w-3.5 text-pulse-pink" />
                Garder les 5 derniers clips ({storageStats.clipsMb.toFixed(0)} Mo)
              </button>
            </div>
          </div>

          {cleanMsg && (
            <p
              className={`mt-3 flex items-center gap-1.5 text-xs font-semibold ${
                cleanMsg.type === "error" ? "text-red-400" : "text-emerald-300"
              }`}
            >
              {cleanMsg.type === "error" ? (
                <AlertCircle className="h-4 w-4 shrink-0" />
              ) : (
                <CheckCircle2 className="h-4 w-4 shrink-0" />
              )}
              {cleanMsg.text}
            </p>
          )}
        </section>
      )}

      {/* V3.5: Export Google Drive (Dossier Vidéo + Miniature + Description) */}
      {health.status === "ok" && (
        <section className="studio-card space-y-4 rounded-3xl border-emerald-500/25 bg-gradient-to-br from-emerald-500/[0.06] via-[#11111B] to-pulse-cyan/[0.05] p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/30">
                <CloudUpload className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-black text-white">
                  Export Google Drive (Dossier + Miniature 9:16 + Description)
                </h3>
                <p className="text-xs text-zinc-400">
                  Envoie chaque clip dans un dossier propre (<code>video.mp4</code>,{" "}
                  <code>miniature.jpg</code>, <code>description.txt</code>) directement dans ton Drive.
                </p>
              </div>
            </div>
            <span
              className={`rounded-full px-3 py-1 text-[11px] font-bold ${
                driveCfg?.ready
                  ? "bg-emerald-500/20 text-emerald-300"
                  : "bg-amber-500/20 text-amber-200"
              }`}
            >
              {driveCfg?.activeMode === "google_api"
                ? "✓ API Google Drive active"
                : driveCfg?.activeMode === "rclone"
                ? "✓ Google Drive Connecté"
                : driveCfg?.activeMode === "local_sync"
                ? "✓ Dossier Cloud synchronisé"
                : "Mode Pack .ZIP (Drive non lié)"}
            </span>
          </div>

          {/* Primary 1-Click Google Drive Sign-In (Zero Google Cloud Console setup!) */}
          {driveCfg?.rcloneInstalled && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-500/35 bg-emerald-500/[0.1] px-4 py-3">
              <div className="min-w-0">
                <p className="text-xs font-extrabold text-white">
                  {driveCfg.rcloneRemote
                    ? `✓ Compte Google Drive connecté (${driveCfg.rcloneRemote}) → dossier ${driveFolderName}`
                    : "Connexion Google Drive en 1 clic (0 configuration Google Cloud)"}
                </p>
                <p className="text-[11px] text-zinc-300">
                  {driveCfg.rcloneRemote
                    ? "Tu peux maintenant cliquer sur « Envoyer dans Drive » dans Mes Clips pour envoyer tes vidéos + miniatures + descriptions !"
                    : "Clique ci-contre, valide ton compte Google une seule fois, et l'envoi direct dans clip.rd54 fonctionne pour toujours."}
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                {driveCfg.rcloneRemote ? (
                  <button
                    type="button"
                    onClick={handleDisconnectQuickDrive}
                    className="rounded-xl border border-white/15 bg-black/40 px-3 py-2 text-xs font-bold text-zinc-200 hover:bg-white/10"
                  >
                    Déconnecter
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={connectingQuickDrive}
                    onClick={handleConnectQuickDrive}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-4 py-2.5 text-xs font-extrabold text-black shadow transition hover:bg-emerald-400 disabled:opacity-50"
                  >
                    <CloudUpload className="h-4 w-4" />
                    {connectingQuickDrive
                      ? "En attente de validation Google..."
                      : "Connecter mon Google Drive"}
                  </button>
                )}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-[11px] font-bold text-zinc-300">
                Nom du dossier dans ton Drive
              </label>
              <input
                type="text"
                value={driveFolderName}
                onChange={(e) => setDriveFolderName(e.target.value)}
                placeholder="clip.rd54"
                className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2.5 text-xs text-white placeholder:text-zinc-500 focus:border-emerald-400 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-bold text-zinc-300">
                Lien ou ID du dossier Google Drive (optionnel)
              </label>
              <input
                type="text"
                value={driveFolderIdInput}
                onChange={(e) => setDriveFolderIdInput(e.target.value)}
                placeholder="https://drive.google.com/drive/folders/..."
                className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2.5 text-xs text-white placeholder:text-zinc-500 focus:border-emerald-400 focus:outline-none"
              />
            </div>
          </div>

          {/* Option 1: Mac Cloud Sync Folder (0 API setup) */}
          <div className="rounded-2xl border border-white/10 bg-black/35 p-3.5 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <p className="flex items-center gap-1.5 text-xs font-bold text-white">
                <FolderOpen className="h-4 w-4 text-pulse-cyan" />
                Méthode rapide Mac : dossier synchronisé (Google Drive Desktop / iCloud / OneDrive)
              </p>
            </div>
            {driveCfg && driveCfg.detectedCloudDirs.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {driveCfg.detectedCloudDirs.map((d) => (
                  <button
                    key={d.path}
                    type="button"
                    onClick={() => {
                      setDriveLocalDirInput(d.path);
                      handleSaveDrive({ localSyncDir: d.path });
                    }}
                    className={`rounded-xl px-2.5 py-1.5 text-[11px] font-bold transition ${
                      driveLocalDirInput === d.path
                        ? "bg-emerald-500 text-black"
                        : "border border-white/10 bg-white/5 text-zinc-200 hover:bg-white/15"
                    }`}
                  >
                    {d.label}
                  </button>
                ))}
              </div>
            )}
            <input
              type="text"
              value={driveLocalDirInput}
              onChange={(e) => setDriveLocalDirInput(e.target.value)}
              placeholder="Ex: /Users/reda/Library/CloudStorage/GoogleDrive-.../Mon Drive"
              className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
            />
            <p className="text-[10px] text-zinc-400">
              Astuce 0 config : installe l&apos;app gratuite <strong>Google Drive pour ordinateur</strong> sur Mac → ClipPulse détecte automatiquement <code>Mon Drive</code> et synchronise tes dossiers vers ton iPhone !
            </p>
          </div>

          {/* Option 2: Direct Google Drive Cloud API (OAuth 2.0) */}
          <details className="rounded-2xl border border-white/10 bg-black/30 p-3.5">
            <summary className="cursor-pointer text-xs font-bold text-zinc-200">
              Option avancée : Connexion directe API Google Drive (OAuth 2.0 — sans app Desktop)
            </summary>
            <div className="mt-3 grid grid-cols-1 gap-2.5 md:grid-cols-2">
              <input
                type="text"
                value={driveClientId}
                onChange={(e) => setDriveClientId(e.target.value)}
                placeholder="Google OAuth Client ID"
                className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-emerald-400 focus:outline-none"
              />
              <input
                type="password"
                value={driveClientSecret}
                onChange={(e) => setDriveClientSecret(e.target.value)}
                placeholder="Google OAuth Client Secret"
                className="w-full rounded-xl border border-white/10 bg-black/50 px-3 py-2 text-xs text-white placeholder:text-zinc-500 focus:border-emerald-400 focus:outline-none"
              />
            </div>
            <div className="mt-2.5 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={handleConnectGoogleDriveOAuth}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-3.5 py-2 text-xs font-extrabold text-black hover:bg-emerald-400"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                Connecter Google Drive (OAuth)
              </button>
              {driveCfg?.googleApiConnected && (
                <button
                  type="button"
                  onClick={() => handleSaveDrive({ clearGoogleTokens: true })}
                  className="rounded-xl border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs font-bold text-red-300 hover:bg-red-500/20"
                >
                  Déconnecter API Drive
                </button>
              )}
            </div>
          </details>

          <div className="flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              disabled={savingDrive}
              onClick={() => handleSaveDrive()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-white px-4 py-2.5 text-xs font-extrabold text-black transition hover:bg-zinc-200 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${savingDrive ? "animate-spin" : ""}`} />
              Enregistrer la config Drive
            </button>
            {driveCfg?.driveFolderId && (
              <a
                href={`https://drive.google.com/drive/folders/${driveCfg.driveFolderId}`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs font-bold text-emerald-300 hover:underline"
              >
                Ouvrir le dossier Drive
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}
          </div>

          {driveMsg && (
            <p
              className={`flex items-center gap-1.5 text-xs font-semibold ${
                driveMsg.type === "error" ? "text-red-400" : "text-emerald-300"
              }`}
            >
              {driveMsg.type === "error" ? (
                <AlertCircle className="h-4 w-4 shrink-0" />
              ) : (
                <CheckCircle2 className="h-4 w-4 shrink-0" />
              )}
              {driveMsg.text}
            </p>
          )}
        </section>
      )}

      {/* V3.0: Official YouTube Session + Custom MP3 Music Upload + Custom Gameplay Video */}
      {health.status === "ok" && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          {/* Official YouTube Browser Auth (fixes YouTube "Sign in to confirm you're not a bot") */}
          <section className="studio-card space-y-3 rounded-3xl p-5">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-emerald-500/15 text-emerald-400">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-black text-white">
                  Session YouTube (anti-blocage bot)
                </h3>
                <p className="text-[11px] text-zinc-400">
                  Si YouTube affiche &laquo; Sign in to confirm you&apos;re not a bot &raquo;,
                  sélectionne le navigateur où tu es connecté à YouTube.
                </p>
              </div>
            </div>

            <div className="grid grid-cols-5 gap-1.5">
              {[
                { id: "", label: "Aucun" },
                { id: "safari", label: "Safari" },
                { id: "chrome", label: "Chrome" },
                { id: "brave", label: "Brave" },
                { id: "firefox", label: "Firefox" },
              ].map((b) => (
                <button
                  key={b.id || "none"}
                  type="button"
                  onClick={() => handleSelectYtBrowser(b.id)}
                  className={`rounded-xl py-2 text-xs font-bold transition ${
                    ytBrowser === b.id
                      ? "bg-pulse-cyan text-black shadow"
                      : "border border-white/10 bg-black/40 text-zinc-300 hover:text-white"
                  }`}
                >
                  {b.label}
                </button>
              ))}
            </div>
            {ytBrowserMsg && (
              <p
                className={`text-xs font-semibold ${
                  ytBrowserMsg.type === "error" ? "text-red-400" : "text-emerald-300"
                }`}
              >
                {ytBrowserMsg.text}
              </p>
            )}

            {/* 1-Click cookies.txt import (works with ANY browser on Mac!) */}
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-500/20 bg-emerald-500/[0.06] px-3 py-2.5">
              <div className="min-w-0">
                <p className="text-[11px] font-bold text-white">
                  {health.hasYoutubeCookiesFile
                    ? "✓ Fichier cookies.txt actif"
                    : "Méthode universelle : Importer cookies.txt"}
                </p>
                <p className="text-[10px] text-zinc-400">
                  Exporte ton fichier via l&apos;extension « Get cookies.txt LOCALLY » depuis ton onglet YouTube connecté
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-1.5">
                {health.hasYoutubeCookiesFile && (
                  <button
                    type="button"
                    onClick={handleDeleteCookiesTxt}
                    className="rounded-lg bg-white/10 p-1.5 text-zinc-300 hover:text-red-400"
                    title="Supprimer cookies.txt"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
                <label className="flex cursor-pointer items-center gap-1.5 rounded-xl bg-emerald-500 px-3 py-1.5 text-[11px] font-extrabold text-black hover:bg-emerald-400">
                  <Upload className="h-3.5 w-3.5" />
                  cookies.txt
                  <input
                    type="file"
                    accept=".txt,text/plain"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      e.currentTarget.value = "";
                      handleUploadCookiesTxt(f);
                    }}
                  />
                </label>
              </div>
            </div>

            {/* Custom Gameplay Video Upload for Split-Screen Retention */}
            <div className="mt-4 border-t border-white/[0.08] pt-4">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Video className="h-4 w-4 text-pulse-pink" />
                  <div>
                    <p className="text-xs font-bold text-white">
                      Vidéo Gameplay Perso (Split-Screen Rétention)
                    </p>
                    <p className="text-[10px] text-zinc-400">
                      {retentionInfo?.hasCustomFile
                        ? `✓ Vidéo enregistrée (${retentionInfo.customSizeMb} Mo)`
                        : "Importe un MP4 GTA / Drift / Parkour utilisé en boucle en bas"}
                    </p>
                  </div>
                </div>
                <label className="flex cursor-pointer items-center gap-1.5 rounded-xl border border-pulse-pink/35 bg-pulse-pink/15 px-3 py-1.5 text-[11px] font-bold text-white hover:bg-pulse-pink/25">
                  <Upload className="h-3.5 w-3.5" />
                  Importer MP4
                  <input
                    type="file"
                    accept="video/mp4,video/quicktime,video/webm"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      e.currentTarget.value = "";
                      handleUploadRetention(f);
                    }}
                  />
                </label>
              </div>
              {retentionMsg && (
                <p
                  className={`mt-2 text-[11px] font-semibold ${
                    retentionMsg.type === "error" ? "text-red-400" : "text-pulse-cyan"
                  }`}
                >
                  {retentionMsg.text}
                </p>
              )}
            </div>
          </section>

          {/* Custom MP3 Music Uploader */}
          <section className="studio-card space-y-3 rounded-3xl p-5">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-pulse-violet/20 text-pulse-cyan">
                <Music2 className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-black text-white">
                  Tes propres Musiques MP3 / WAV
                </h3>
                <p className="text-[11px] text-zinc-400">
                  Remplace n&apos;importe quel preset audio par ton propre son TikTok ou instru (mixé en Auto-Ducking)
                </p>
              </div>
            </div>

            <div className="space-y-2">
              {(customTracks.length > 0
                ? customTracks
                : [
                    { preset: "phonk_drive", hasCustom: false, filename: null, sizeMb: 0 },
                    { preset: "suspense_story", hasCustom: false, filename: null, sizeMb: 0 },
                    { preset: "luxury_trap", hasCustom: false, filename: null, sizeMb: 0 },
                    { preset: "hype_electro", hasCustom: false, filename: null, sizeMb: 0 },
                    { preset: "lofi_podcast", hasCustom: false, filename: null, sizeMb: 0 },
                  ]
              ).map((slot) => (
                <div
                  key={slot.preset}
                  className="flex items-center justify-between gap-2 rounded-2xl border border-white/[0.08] bg-black/40 px-3 py-2"
                >
                  <div className="min-w-0">
                    <p className="text-xs font-bold text-white">{slot.preset}</p>
                    <p className="truncate text-[10px] text-zinc-400">
                      {slot.hasCustom
                        ? `✓ Perso : ${slot.filename} (${slot.sizeMb} Mo)`
                        : "Beat studio intégré ClipPulse"}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    {slot.hasCustom && (
                      <button
                        type="button"
                        onClick={() => handleDeleteMusic(slot.preset)}
                        className="rounded-lg bg-white/5 p-1.5 text-zinc-400 hover:text-red-400"
                        title="Revenir au beat intégré"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                    <label className="flex cursor-pointer items-center gap-1 rounded-xl border border-pulse-cyan/35 bg-pulse-cyan/10 px-2.5 py-1 text-[11px] font-bold text-pulse-cyan hover:bg-pulse-cyan/20">
                      <Upload className="h-3 w-3" />
                      MP3
                      <input
                        type="file"
                        accept="audio/mpeg,audio/wav,audio/mp4,.mp3,.wav,.m4a"
                        className="hidden"
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          e.currentTarget.value = "";
                          handleUploadMusic(slot.preset, f);
                        }}
                      />
                    </label>
                  </div>
                </div>
              ))}
            </div>
            {musicUploadMsg && (
              <p
                className={`text-xs font-semibold ${
                  musicUploadMsg.type === "error" ? "text-red-400" : "text-emerald-300"
                }`}
              >
                {musicUploadMsg.text}
              </p>
            )}
          </section>
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Backend Connection Card */}
        <section className="studio-card rounded-3xl p-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div
                className={`flex h-11 w-11 items-center justify-center rounded-2xl ${
                  health.status === "ok"
                    ? "bg-emerald-500/15 text-emerald-400"
                    : "bg-amber-500/15 text-amber-400"
                }`}
              >
                {health.status === "ok" ? (
                  <Server className="h-5 w-5" />
                ) : (
                  <WifiOff className="h-5 w-5" />
                )}
              </div>
              <div>
                <h3 className="text-sm font-bold text-white">
                  Serveur Vidéo Backend
                </h3>
                <p className="text-xs text-zinc-400">
                  {health.status === "ok"
                    ? "Connecté — export MP4 9:16 + audio actif"
                    : "Non connecté — Mode Démo actif"}
                </p>
              </div>
            </div>
            <span
              className={`rounded-full px-3 py-1 text-[11px] font-bold ${
                health.status === "ok"
                  ? "bg-emerald-500/20 text-emerald-300"
                  : "bg-amber-500/20 text-amber-300"
              }`}
            >
              {health.status === "ok" ? "En ligne" : "Hors ligne"}
            </span>
          </div>

          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <div className="rounded-2xl border border-white/[0.08] bg-black/40 p-2.5 text-center">
              <p className="text-[10px] text-zinc-500">FFmpeg 9:16</p>
              <p
                className={`mt-0.5 text-xs font-bold ${
                  health.ffmpeg ? "text-emerald-400" : "text-zinc-400"
                }`}
              >
                {health.ffmpeg ? "Actif" : "Inactif"}
              </p>
            </div>
            <div className="rounded-2xl border border-white/[0.08] bg-black/40 p-2.5 text-center">
              <p className="text-[10px] text-zinc-500">yt-dlp</p>
              <p
                className={`mt-0.5 text-xs font-bold ${
                  health.ytDlp ? "text-emerald-400" : "text-zinc-400"
                }`}
              >
                {health.ytDlp ? "Actif" : "Inactif"}
              </p>
            </div>
            <div className="rounded-2xl border border-white/[0.08] bg-black/40 p-2.5 text-center">
              <p className="text-[10px] text-zinc-500">Mix Musique</p>
              <p
                className={`mt-0.5 text-xs font-bold ${
                  health.musicEngine ? "text-pulse-cyan" : "text-zinc-400"
                }`}
              >
                {health.musicEngine ? "Auto-Duck" : "Prêt"}
              </p>
            </div>
            <div className="rounded-2xl border border-white/[0.08] bg-black/40 p-2.5 text-center">
              <p className="text-[10px] text-zinc-500">IA Scènes</p>
              <p className="mt-0.5 truncate text-xs font-bold text-pulse-cyan">
                {health.aiProvider}
              </p>
            </div>
          </div>

          <div className="mt-5 space-y-3">
            <label className="block text-xs font-semibold text-zinc-300">
              URL du serveur distant (laisser vide en local sur ton Mac)
            </label>
            <input
              type="url"
              value={urlInput}
              onChange={(e) => setUrlInput(e.target.value)}
              placeholder="Automatique en local (ou https://ton-api.up.railway.app)"
              className="w-full rounded-2xl border border-white/10 bg-black/50 px-4 py-3 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
            />
            <label className="block text-xs font-semibold text-zinc-300">
              Jeton d&apos;API (si ton backend est protégé par CLIPPULSE_API_TOKEN)
            </label>
            <input
              type="password"
              autoComplete="off"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              placeholder="Laisser vide en local"
              className="w-full rounded-2xl border border-white/10 bg-black/50 px-4 py-3 text-xs text-white placeholder:text-zinc-500 focus:border-pulse-cyan focus:outline-none"
            />
            <button
              type="button"
              disabled={testing}
              onClick={handleSaveAndTest}
              className="flex w-full items-center justify-center gap-2 rounded-2xl bg-white py-3 text-xs font-extrabold text-black transition hover:bg-zinc-200 active:scale-95 disabled:opacity-60"
            >
              <RefreshCw className={`h-4 w-4 ${testing ? "animate-spin" : ""}`} />
              Enregistrer &amp; tester la connexion
            </button>

            {savedMsg && (
              <p
                className={`flex items-center gap-1.5 text-xs ${
                  savedMsg.type === "error" ? "text-red-400" : "text-pulse-cyan"
                }`}
              >
                {savedMsg.type === "error" ? (
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                )}
                {savedMsg.text}
              </p>
            )}
          </div>
        </section>

        {/* Lovable + iPhone 18 Pro Deployment Guide */}
        <section className="studio-card space-y-3.5 rounded-3xl p-5">
          <div className="flex items-center gap-2">
            <Globe className="h-4 w-4 text-pulse-cyan" />
            <h3 className="text-sm font-bold text-white">
              Guide Lovable + iPhone 18 Pro
            </h3>
          </div>

          <ol className="space-y-2.5 text-xs leading-relaxed text-zinc-300">
            <li className="rounded-2xl border border-white/[0.06] bg-black/35 p-3">
              <span className="font-bold text-pulse-pink">
                1. GitHub → Lovable :
              </span>{" "}
              Pousse ce dossier sur GitHub et importe-le dans Lovable. Le design
              adaptatif Ordinateur + iPhone 18 Pro est prêt et modifiable au
              prompt.
            </li>
            <li className="rounded-2xl border border-white/[0.06] bg-black/35 p-3">
              <span className="font-bold text-pulse-cyan">
                2. Backend Vidéo &amp; Audio (Railway / Render) :
              </span>{" "}
              Déploie le dossier <code className="text-white">/backend</code>{" "}
              (Dockerfile prêt) et ajoute ta clé{" "}
              <code className="text-white">GEMINI_API_KEY</code> dans les
              variables d&apos;environnement.
            </li>
            <li className="rounded-2xl border border-white/[0.06] bg-black/35 p-3">
              <span className="font-bold text-emerald-400">
                3. Installation iPhone 18 Pro :
              </span>{" "}
              Ouvre l&apos;URL dans Safari → <strong>Partager</strong> →{" "}
              <strong>Sur l&apos;écran d&apos;accueil</strong>.
            </li>
          </ol>

          <div className="space-y-2 pt-1">
            <div className="flex items-center gap-2.5 rounded-2xl border border-white/[0.07] bg-white/[0.03] p-3 text-[11px] text-zinc-400">
              <Music2 className="h-4 w-4 shrink-0 text-pulse-cyan" />
              <span>
                Dépose tes propres MP3 dans{" "}
                <code className="text-zinc-200">backend/assets/music/</code>{" "}
                (ex: <code className="text-zinc-200">phonk_drive.mp3</code>) ou
                profite des pistes intégrées avec Auto-Ducking.
              </span>
            </div>

            <div className="flex items-center gap-2.5 rounded-2xl border border-white/[0.07] bg-white/[0.03] p-3 text-[11px] text-zinc-400">
              <Cpu className="h-4 w-4 shrink-0 text-pulse-violet" />
              <span>
                Export MP4 H.264 1080×1920 30fps, audio AAC 160kbps normalisé
                (-14 LUFS) prêt pour TikTok, Reels &amp; Shorts.
              </span>
            </div>

            <div className="flex items-center gap-2.5 rounded-2xl border border-white/[0.07] bg-white/[0.03] p-3 text-[11px] text-zinc-400">
              <Smartphone className="h-4 w-4 shrink-0 text-pulse-pink" />
              <span>
                Connecté automatiquement sur Mac et iPhone sur le même Wi-Fi.
              </span>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
