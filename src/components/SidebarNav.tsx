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
    badge?: number;
  }> = [
    {
      id: "create",
      label: "Studio Clips",
      desc: "Lien YouTube → 9:16",
      icon: Sparkles,
    },
    {
      id: "clips",
      label: "Mes Clips",
      desc: "Export & édition MP4",
      icon: Clapperboard,
      badge: clipCount,
    },
    {
      id: "schedule",
      label: "Planning Auto",
      desc: "1/jour aux pics TikTok",
      icon: CalendarClock,
      badge: scheduledCount,
    },
    {
      id: "trends",
      label: "Idées Virales",
      desc: "Radar tendances",
      icon: Flame,
    },
    {
      id: "settings",
      label: "Moteur & App",
      desc: "Clé IA, FFmpeg & iOS",
      icon: Settings2,
    },
  ];

  return (
    <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-white/[0.08] bg-[#0B0B12]/95 px-4 py-6 backdrop-blur-2xl lg:flex">
      {/* Brand */}
      <div className="mb-8 flex items-center gap-3 px-2">
        <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-gradient-to-tr from-pulse-pink via-pulse-violet to-pulse-cyan shadow-neonPink">
          <Sparkles className="h-5 w-5 text-white" />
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
      <nav className="flex-1 space-y-1.5">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onChangeTab(item.id)}
              className={`group flex w-full items-center gap-3 rounded-2xl px-3.5 py-3 text-left transition-all ${
                active
                  ? "bg-gradient-to-r from-pulse-pink/15 via-pulse-violet/10 to-transparent text-white ring-1 ring-white/15"
                  : "text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-100"
              }`}
            >
              <div
                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition ${
                  active
                    ? "bg-white/10 text-pulse-cyan shadow-inner"
                    : "bg-white/[0.03] text-zinc-400 group-hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-sm font-bold">{item.label}</span>
                  {item.badge !== undefined && item.badge > 0 && (
                    <span className="rounded-full bg-pulse-pink px-2 py-0.5 text-[10px] font-black text-white">
                      {item.badge}
                    </span>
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
          className={`flex w-full items-center justify-between rounded-2xl border px-3.5 py-2.5 text-left transition ${
            health.status === "ok"
              ? "border-emerald-500/30 bg-emerald-500/10"
              : "border-white/10 bg-white/[0.03] hover:border-white/20"
          }`}
        >
          <div className="flex items-center gap-2.5">
            {health.status === "ok" ? (
              <Wifi className="h-4 w-4 text-emerald-400" />
            ) : (
              <WifiOff className="h-4 w-4 text-amber-400" />
            )}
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

        <div className="flex items-center justify-between rounded-xl bg-white/[0.02] px-3 py-2 text-[10px] text-zinc-500">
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
