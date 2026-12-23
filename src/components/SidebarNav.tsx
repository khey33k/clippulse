import {
  CalendarClock,
  Clapperboard,
  Flame,
  Monitor,
  Settings2,
  Smartphone,
  Sparkles,
  Wifi,
  WifiOff,
} from "lucide-react";
import { AppTab, BackendHealth } from "@/types/clip";

interface SidebarNavProps {
  activeTab: AppTab;
  onChangeTab: (tab: AppTab) => void;
  clipCount: number;
  scheduledCount: number;
  health: BackendHealth;
}

export function SidebarNav({
  activeTab,
  onChangeTab,
  clipCount,
  scheduledCount,
  health,
}: SidebarNavProps) {
  const navItems: Array<{
    id: AppTab;
    label: string;
    desc: string;
    icon: typeof Sparkles;
    shortcut: string;
    badge?: number;
  }> = [
    {
      id: "create",
      label: "Studio Clips",
      desc: "Lien YouTube → 9:16",
      icon: Sparkles,
      shortcut: "1",
    },
    {
      id: "clips",
      label: "Mes Clips",
      desc: "Export & édition MP4",
      icon: Clapperboard,
      shortcut: "2",
      badge: clipCount,
    },
    {
      id: "schedule",
      label: "Planning Auto",
      desc: "1/jour aux pics TikTok",
      icon: CalendarClock,
      shortcut: "3",
      badge: scheduledCount,
    },
    {
      id: "trends",
      label: "Idées Virales",
      desc: "Radar tendances",
      icon: Flame,
      shortcut: "4",
    },
    {
      id: "settings",
      label: "Moteur & App",
      desc: "Clé IA, FFmpeg & iOS",
      icon: Settings2,
      shortcut: "5",
    },
  ];

  return (
    <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-white/[0.08] bg-[#0A0A12]/95 px-4 py-6 backdrop-blur-2xl lg:flex">
      {/* Brand */}
      <div className="mb-7 flex items-center gap-3 px-2">
        <div className="relative flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-tr from-pulse-pink via-pulse-violet to-pulse-cyan shadow-neonPink ring-1 ring-white/25">
          <Sparkles className="h-5 w-5 text-white drop-shadow" />
        </div>
        <div>
          <h1 className="text-lg font-black tracking-tight text-white">
            Clip<span className="gradient-text">Pulse</span>
          </h1>
          <p className="text-[11px] font-medium text-zinc-400">
            Pro Studio • TikTok &amp; Reels
          </p>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-1.5" aria-label="Navigation principale">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onChangeTab(item.id)}
              title={`${item.label} (touche ${item.shortcut})`}
              className={`group relative flex w-full items-center gap-3 overflow-hidden rounded-2xl px-3.5 py-3 text-left transition-all duration-200 active:scale-[0.985] ${
                active
                  ? "bg-gradient-to-r from-pulse-pink/16 via-pulse-violet/10 to-white/[0.02] text-white ring-1 ring-white/15 shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]"
                  : "text-zinc-400 hover:bg-white/[0.045] hover:text-zinc-100"
              }`}
            >
              {active && (
                <span className="absolute inset-y-2.5 left-0 w-1 rounded-r-full bg-gradient-to-b from-pulse-pink via-pulse-violet to-pulse-cyan shadow-[0_0_12px_rgba(254,44,85,0.75)]" />
              )}
              <div
                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-all duration-200 ${
                  active
                    ? "bg-white/10 text-pulse-cyan shadow-inner ring-1 ring-white/10"
                    : "bg-white/[0.03] text-zinc-400 group-hover:bg-white/[0.06] group-hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-sm font-bold">{item.label}</span>
                  {item.badge !== undefined && item.badge > 0 ? (
                    <span className="rounded-full bg-gradient-to-r from-pulse-pink to-rose-500 px-2 py-0.5 text-[10px] font-black text-white shadow-[0_0_10px_rgba(254,44,85,0.4)]">
                      {item.badge}
                    </span>
                  ) : (
                    <kbd className="hidden rounded-md border border-white/10 bg-white/[0.04] px-1.5 py-0.5 font-mono text-[9px] font-semibold text-zinc-500 transition group-hover:border-white/20 group-hover:text-zinc-300 xl:inline-block">
                      {item.shortcut}
                    </kbd>
                  )}
                </div>
                <p className="truncate text-[11px] text-zinc-500">{item.desc}</p>
              </div>
            </button>
          );
        })}
      </nav>

      {/* Bottom Engine & Device Card */}
      <div className="mt-4 space-y-2.5 border-t border-white/[0.07] pt-4">
        <button
          type="button"
          onClick={() => onChangeTab("settings")}
          className={`flex w-full items-center justify-between rounded-2xl border px-3.5 py-2.5 text-left transition-all duration-200 hover:brightness-110 ${
            health.status === "ok"
              ? "border-emerald-500/30 bg-emerald-500/10 shadow-[0_0_24px_rgba(16,185,129,0.08)]"
              : "border-white/10 bg-white/[0.03] hover:border-white/20"
          }`}
        >
          <div className="flex items-center gap-2.5">
            <div className="relative flex items-center justify-center">
              {health.status === "ok" ? (
                <>
                  <span className="absolute h-5 w-5 animate-ping rounded-full bg-emerald-400/20" />
                  <Wifi className="relative h-4 w-4 text-emerald-400" />
                </>
              ) : (
                <WifiOff className="h-4 w-4 text-amber-400" />
              )}
            </div>
            <div>
              <p className="text-xs font-bold text-white">
                {health.status === "ok"
                  ? health.ffmpeg
                    ? "Moteur FFmpeg Actif"
                    : "Serveur Actif (FFmpeg manquant)"
                  : "Mode Démo Rapide"}
              </p>
              <p className="text-[10px] text-zinc-400">
                {health.status === "ok"
                  ? `IA : ${health.aiProvider}`
                  : "Connecter le serveur MP4"}
              </p>
            </div>
          </div>
        </button>

        <div className="flex items-center justify-between rounded-xl border border-white/[0.05] bg-white/[0.02] px-3 py-2 text-[10px] text-zinc-500">
          <span className="flex items-center gap-1">
            <Monitor className="h-3 w-3 text-pulse-cyan" /> Desktop Pro
          </span>
          <span className="flex items-center gap-1">
            <Smartphone className="h-3 w-3 text-pulse-pink" /> iPhone 18 Pro
          </span>
        </div>
      </div>
    </aside>
  );
}
