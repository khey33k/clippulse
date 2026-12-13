import { useEffect, useState } from "react";
import { Share, Smartphone, X } from "lucide-react";

export function IphoneInstallBanner() {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    try {
      const dismissed = localStorage.getItem("clippulse_ios_banner_dismissed");
      if (dismissed) return;
    } catch {
      // Ignore Safari private mode storage restriction
    }

    const ua = window.navigator.userAgent;
    const isIos = /iPhone|iPad|iPod/i.test(ua);
    const isStandalone =
      window.matchMedia("(display-mode: standalone)").matches ||
      // @ts-expect-error Safari proprietary standalone property
      Boolean(window.navigator.standalone);

    if (isIos && !isStandalone) {
      setVisible(true);
    }
  }, []);

  if (!visible) return null;

  return (
    <div className="mb-4 flex items-start gap-3 rounded-2xl border border-pulse-cyan/30 bg-gradient-to-r from-pulse-cyan/10 via-pulse-card to-pulse-pink/10 p-3.5 text-xs">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-pulse-cyan/15 text-pulse-cyan">
        <Smartphone className="h-5 w-5" />
      </div>
      <div className="flex-1 leading-relaxed text-zinc-200">
        <p className="font-semibold text-white">Installe ClipPulse sur ton iPhone</p>
        <p className="mt-0.5 text-zinc-400">
          Appuie sur <Share className="mx-0.5 inline h-3.5 w-3.5 text-pulse-cyan" /> dans Safari puis{" "}
          <span className="font-medium text-white">« Sur l&apos;écran d&apos;accueil »</span> pour l&apos;utiliser
          comme une vraie app.
        </p>
      </div>
      <button
        type="button"
        aria-label="Fermer"
        onClick={() => {
          try {
            localStorage.setItem("clippulse_ios_banner_dismissed", "1");
          } catch {}
          setVisible(false);
        }}
        className="rounded-lg p-1 text-zinc-500 hover:text-white"
      >
        <X className="h-4 w-4" />
      </button>
    </div>
  );
}
