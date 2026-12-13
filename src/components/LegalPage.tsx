import { ArrowLeft, Check, Copy, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";

interface LegalPageProps {
  mode: "terms" | "privacy" | "tiktok_callback";
  onBackHome: () => void;
}

export function LegalPage({ mode, onBackHome }: LegalPageProps) {
  const [copied, setCopied] = useState(false);
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  if (mode === "tiktok_callback") {
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code") || "";
    const error = params.get("error_description") || params.get("error") || "";

    return (
      <div className="mx-auto max-w-xl px-4 py-14 text-white">
        <div className="studio-card space-y-4 rounded-3xl p-6">
          <div className="flex items-center gap-2 text-pulse-cyan">
            <ShieldCheck className="h-5 w-5" />
            <h1 className="text-lg font-black">Connexion TikTok OAuth</h1>
          </div>

          {error ? (
            <p className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
              Erreur TikTok : {error}
            </p>
          ) : code ? (
            <div className="space-y-3">
              <p className="text-xs text-zinc-300">
                Code d&apos;autorisation TikTok reçu ! Copie-le pour générer ton
                access token OAuth :
              </p>
              <div className="flex items-center gap-2 rounded-xl border border-white/10 bg-black/50 p-3">
                <code className="flex-1 break-all text-xs text-pulse-cyan">
                  {code}
                </code>
                <button
                  type="button"
                  onClick={() => {
                    try {
                      if (navigator.clipboard?.writeText) {
                        navigator.clipboard.writeText(code).catch(() => {});
                      }
                    } catch {
                      // Non-HTTPS context without Clipboard API
                    }
                    setCopied(true);
                    if (copyTimerRef.current !== null) {
                      window.clearTimeout(copyTimerRef.current);
                    }
                    copyTimerRef.current = window.setTimeout(() => {
                      setCopied(false);
                      copyTimerRef.current = null;
                    }, 2000);
                  }}
                  className="shrink-0 rounded-lg bg-white/10 px-3 py-1.5 text-xs font-bold text-white"
                >
                  {copied ? (
                    <Check className="h-4 w-4 text-emerald-400" />
                  ) : (
                    <Copy className="h-4 w-4" />
                  )}
                </button>
              </div>
            </div>
          ) : (
            <p className="text-xs text-zinc-400">
              Page de redirection OAuth TikTok prête pour ClipPulse.
            </p>
          )}

          <button
            type="button"
            onClick={onBackHome}
            className="inline-flex items-center gap-1.5 rounded-xl bg-white px-4 py-2 text-xs font-extrabold text-black"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Retour à ClipPulse
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 text-white">
      <div className="studio-card space-y-5 rounded-3xl p-6 sm:p-8">
        <button
          type="button"
          onClick={onBackHome}
          className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-semibold text-zinc-300 hover:text-white"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Retour à ClipPulse
        </button>

        {mode === "terms" ? (
          <>
            <div>
              <h1 className="text-2xl font-black gradient-text">
                Conditions d&apos;Utilisation — ClipPulse
              </h1>
              <p className="mt-1 text-xs text-zinc-400">
                Terms of Service • Dernière mise à jour : 10 décembre 2026
              </p>
            </div>
            <div className="space-y-4 text-sm leading-relaxed text-zinc-300">
              <section>
                <h2 className="font-bold text-pulse-cyan">
                  1. Présentation du service
                </h2>
                <p className="mt-1">
                  ClipPulse est une application web et mobile (PWA) permettant aux
                  créateurs de monter au format vertical 9:16, sous-titrer et
                  planifier la publication de courts extraits vidéo vers leurs
                  propres comptes sociaux, y compris via la TikTok Content Posting
                  API.
                </p>
              </section>
              <section>
                <h2 className="font-bold text-pulse-cyan">
                  2. Droits &amp; responsabilité utilisateur
                </h2>
                <p className="mt-1">
                  Vous garantissez disposer des autorisations nécessaires sur les
                  vidéos que vous éditez et publiez, et vous vous engagez à
                  respecter les Conditions d&apos;Utilisation et Règles
                  Communautaires de TikTok.
                </p>
              </section>
              <section>
                <h2 className="font-bold text-pulse-cyan">
                  3. Intégration TikTok API
                </h2>
                <p className="mt-1">
                  La connexion TikTok est strictement volontaire via OAuth.
                  ClipPulse n&apos;envoie des vidéos (brouillons ou publication
                  directe) qu&apos;aux créneaux que vous programmez. L&apos;accès
                  est révocable à tout moment depuis votre compte TikTok.
                </p>
              </section>
            </div>
          </>
        ) : (
          <>
            <div>
              <h1 className="text-2xl font-black gradient-text">
                Politique de Confidentialité — ClipPulse
              </h1>
              <p className="mt-1 text-xs text-zinc-400">
                Privacy Policy • Dernière mise à jour : 10 décembre 2026
              </p>
            </div>
            <div className="space-y-4 text-sm leading-relaxed text-zinc-300">
              <section>
                <h2 className="font-bold text-pulse-cyan">
                  1. Données collectées
                </h2>
                <p className="mt-1">
                  ClipPulse traite uniquement les liens vidéo, réglages de montage
                  et, si vous activez l&apos;intégration TikTok, le jeton OAuth
                  nécessaire au téléversement de vos propres vidéos via la TikTok
                  Content Posting API.
                </p>
              </section>
              <section>
                <h2 className="font-bold text-pulse-cyan">
                  2. Aucune revente de données
                </h2>
                <p className="mt-1">
                  Vos données et jetons d&apos;accès ne sont jamais vendus, loués
                  ni partagés à des tiers publicitaires. Les fichiers temporaires
                  de montage sont supprimés automatiquement.
                </p>
              </section>
              <section>
                <h2 className="font-bold text-pulse-cyan">
                  3. Suppression &amp; révocation
                </h2>
                <p className="mt-1">
                  Vous pouvez supprimer vos clips et créneaux programmés à tout
                  moment dans ClipPulse, et révoquer l&apos;accès de l&apos;app
                  depuis les paramètres de votre compte TikTok.
                </p>
              </section>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
