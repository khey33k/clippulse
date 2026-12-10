import { useState } from "react";
import {
  CheckCircle2,
  Cpu,
  Globe,
  Music2,
  RefreshCw,
  Server,
  Smartphone,
  WifiOff,
} from "lucide-react";
import { checkBackendHealth, getApiBaseUrl, setApiBaseUrl } from "@/lib/api";
import { BackendHealth } from "@/types/clip";

interface SettingsViewProps {
  health: BackendHealth;
  onHealthUpdated: (next: BackendHealth) => void;
}

export function SettingsView({ health, onHealthUpdated }: SettingsViewProps) {
  const [urlInput, setUrlInput] = useState(getApiBaseUrl());
  const [testing, setTesting] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const handleSaveAndTest = async () => {
    setTesting(true);
    setSavedMsg(null);
    setApiBaseUrl(urlInput);
    const next = await checkBackendHealth(urlInput);
    onHealthUpdated(next);
    setTesting(false);
    setSavedMsg(
      next.status === "ok"
        ? "Connexion réussie ! Moteur vidéo FFmpeg + mixeur musique prêts."
        : urlInput.trim()
        ? "Serveur injoignable. Vérifie l'URL et que le backend tourne."
        : "URL effacée : Mode Démo réactivé."
    );
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-black tracking-tight text-white lg:text-2xl">
          Moteur Vidéo &amp; Déploiement
        </h2>
        <p className="text-xs text-zinc-400 lg:text-sm">
          Connecte ton serveur FFmpeg (Railway / Render / Mac) et installe
          ClipPulse sur ton iPhone 18 Pro.
        </p>
      </div>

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

          {/* Capabilities Grid */}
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
              URL du serveur backend (Railway, Render ou local)
            </label>
            <input
              type="url"
              value={urlInput}
              onChange={(e) => setUrlInput(e.target.value)}
              placeholder="https://clippulse-api.up.railway.app"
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
              <p className="flex items-center gap-1.5 text-xs text-pulse-cyan">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                {savedMsg}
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
              <code className="text-white">GEMINI_API_KEY</code>.
            </li>
            <li className="rounded-2xl border border-white/[0.06] bg-black/35 p-3">
              <span className="font-bold text-emerald-400">
                3. Installation iPhone 18 Pro :
              </span>{" "}
              Ouvre l&apos;URL dans Safari → <strong>Partager</strong> →{" "}
              <strong>Sur l&apos;écran d&apos;accueil</strong> (plein écran
              Dynamic Island + dock flottant Liquid Glass).
            </li>
          </ol>

          <div className="space-y-2 pt-1">
            <div className="flex items-center gap-2.5 rounded-2xl border border-white/[0.07] bg-white/[0.03] p-3 text-[11px] text-zinc-400">
              <Music2 className="h-4 w-4 shrink-0 text-pulse-cyan" />
              <span>
                Tu peux aussi déposer tes propres MP3 dans{" "}
                <code className="text-zinc-200">backend/assets/music/</code>{" "}
                (ex: <code className="text-zinc-200">phonk_drive.mp3</code>).
                Sinon le synthétiseur intégré génère automatiquement une piste
                libre de droits mixée avec Auto-Ducking.
              </span>
            </div>

            <div className="flex items-center gap-2.5 rounded-2xl border border-white/[0.07] bg-white/[0.03] p-3 text-[11px] text-zinc-400">
              <Cpu className="h-4 w-4 shrink-0 text-pulse-violet" />
              <span>
                Export MP4 H.264 1080×1920 30fps, audio AAC 160kbps normalisé
                (-14 LUFS) prêt pour Pellicule iOS, TikTok &amp; Reels.
              </span>
            </div>

            <div className="flex items-center gap-2.5 rounded-2xl border border-white/[0.07] bg-white/[0.03] p-3 text-[11px] text-zinc-400">
              <Smartphone className="h-4 w-4 shrink-0 text-pulse-pink" />
              <span>
                Interface testée pour les grands écrans Desktop (2–3 colonnes +
                aperçu 9:16 en direct) et le format portrait iPhone 18 Pro.
              </span>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
