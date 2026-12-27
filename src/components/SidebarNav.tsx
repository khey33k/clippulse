import {
  CalendarClock,
  Clapperboard,
  Flame,
  Loader2,
  Monitor,
  Settings2,
  Smartphone,
  Sparkles,
  Wifi,
  WifiOff,
} from "lucide-react";
import { AppTab, BackendHealth, JobStatus } from "@/types/clip";

interface SidebarNavProps {
  activeTab: AppTab;
  onChangeTab: (tab: AppTab) => void;
  clipCount: number;
  scheduledCount: number;
  health: BackendHealth;
  activeJob?: JobStatus | null;
  isGenerating?: boolean;
}

export function SidebarNav({
  activeTab,
  onChangeTab,
  clipCount,
  scheduledCount,
  health,
  activeJob,
  isGenerating,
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
      label: "Studio",
      desc: "9 formats IA & 9:16",
      icon: Sparkles,
      shortcut: "1",
    },
    {
      id: "clips",
      label: "Bibliothèque",
      desc: "Exports, covers & Drive",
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
      label: "Radar Viral",
      desc: "Idées & sources chaudes",
      icon: Flame,
      shortcut: "4",
    },
    {
      id: "settings",
      label: "Moteur & App",
      desc: "Clés IA, Drive & iOS",
      icon: Settings2,
      shortcut: "5",
    },
  ];

  const progressPct = activeJob ? Math.round(activeJob.progress) : 0;

  return (
    <aside className="fixed inset-y-0 left-0 z-30 hidden w-[252px] flex-col border-r border-white/[0.065] bg-[#080A0F]/95 px-3.5 py-5 backdrop-blur-2xl lg:flex">
      {/* Brand Lockup */}
      <button
        type="button"
        onClick={() => onChangeTab("create")}
        className="mb-6 flex items-center gap-3 rounded-2xl px-2 py-1.5 text-left transition hover:bg-white/[0.03]"
      >
        <div className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-b from-pulse-pink to-rose-600 shadow-neonPink ring-1 ring-white/25">
          <Sparkles className="h-[18px] w-[18px] text-white" />
        </div>
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <h1 className="text-[16px] font-extrabold tracking-tight text-white">
              Clip<span className="text-pulse-pink">Pulse</span>
            </h1>
            <span className="rounded-md border border-white/10 bg-white/[0.05] px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-wider text-zinc-400">
              PRO
            </span>
          </div>
          <p className="truncate text-[11px] font-medium text-zinc-500">
            Atelier Vidéo 9:16
          </p>
        </div>
      </button>

      {/* Section Label */}
      <div className="mb-2 px-2.5">
        <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-500">
          Espace de travail
        </span>
      </div>

      {/* Primary Navigation */}
      <nav className="flex-1 space-y-1" aria-label="Navigation principale">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onChangeTab(item.id)}
              title={`${item.label} (touche ${item.shortcut})`}
              className={`group relative flex w-full items-center gap-3 rounded-xl px-2.5 py-2.5 text-left transition-all duration-150 active:scale-[0.99] ${
                active
                  ? "bg-white/[0.075] text-white ring-1 ring-white/[0.11] shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]"
                  : "text-zinc-400 hover:bg-white/[0.035] hover:text-zinc-100"
              }`}
            >
              {active && (
                <span className="absolute inset-y-2 left-0 w-[3px] rounded-r-full bg-pulse-pink shadow-[0_0_10px_rgba(255,46,91,0.7)]" />
              )}
              <div
                className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg transition-colors ${
                  active
                    ? "bg-pulse-pink/15 text-pulse-pink ring-1 ring-pulse-pink/30"
                    : "bg-white/[0.03] text-zinc-500 group-hover:bg-white/[0.06] group-hover:text-zinc-200"
                }`}
              >
                <Icon className="h-[16px] w-[16px]" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-[13px] font-semibold tracking-tight">
                    {item.label}
                  </span>
                  {item.badge !== undefined && item.badge > 0 ? (
                    <span
                      className={`rounded-full px-1.5 py-0.5 font-mono text-[10px] font-bold tabular-nums ${
                        active
                          ? "bg-pulse-pink text-white"
                          : "bg-white/[0.08] text-zinc-300"
                      }`}
                    >
                      {item.badge}
                    </span>
                  ) : (
                    <kbd className="hidden rounded border border-white/[0.08] bg-white/[0.03] px-1.5 py-0.5 font-mono text-[9px] font-medium text-zinc-500 transition group-hover:border-white/15 group-hover:text-zinc-300 xl:inline-block">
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

      {/* Active Render Status Pill (visible across all tabs) */}
      {isGenerating && activeJob && (
        <button
          type="button"
          onClick={() => onChangeTab("create")}
          className="mb-3 rounded-xl border border-pulse-cyan/30 bg-pulse-cyan/[0.07] p-3 text-left transition hover:bg-pulse-cyan/[0.11]"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-[11px] font-semibold text-white">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-pulse-cyan" />
              Rendu en cours
            </span>
            <span className="font-mono text-[11px] font-bold tabular-nums text-pulse-cyan">
              {progressPct}%
            </span>
          </div>
          <p className="mt-1 truncate text-[10px] text-zinc-400">
            {activeJob.stepLabel}
          </p>
          <div className="mt-2 h-1 overflow-hidden rounded-full bg-black/50">
            <div
              className="h-full rounded-full bg-pulse-cyan transition-all duration-500"
              style={{ width: `${Math.max(8, progressPct)}%` }}
            />
          </div>
        </button>
      )}

      {/* Bottom Engine Health & Device Card */}
      <div className="mt-3 space-y-2 border-t border-white/[0.06] pt-3.5">
        <button
          type="button"
          onClick={() => onChangeTab("settings")}
          className={`flex w-full items-center gap-2.5 rounded-xl border px-3 py-2.5 text-left transition ${
            health.status === "ok"
              ? "border-emerald-500/25 bg-emerald-500/[0.06] hover:border-emerald-500/40"
              : "border-white/[0.08] bg-white/[0.025] hover:border-white/15"
          }`}
        >
          <div className="relative flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-black/40">
            {health.status === "ok" ? (
              <>
                <span className="absolute h-2 w-2 animate-ping rounded-full bg-emerald-400/50" />
                <Wifi className="relative h-3.5 w-3.5 text-emerald-400" />
              </>
            ) : (
              <WifiOff className="h-3.5 w-3.5 text-amber-400" />
            )}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-[11px] font-semibold text-white">
              {health.status === "ok"
                ? health.ffmpeg
                  ? "Moteur FFmpeg Prêt"
                  : "Serveur Actif"
                : "Mode Démo"}
            </p>
            <p className="truncate font-mono text-[10px] text-zinc-400">
              {health.status === "ok" ? health.aiProvider : "Connecter le backend"}
            </p>
          </div>
        </button>

        <div className="flex items-center justify-between px-1.5 text-[10px] font-medium text-zinc-500">
          <span className="flex items-center gap-1">
            <Monitor className="h-3 w-3 text-zinc-400" /> Desktop
          </span>
          <span className="h-1 w-1 rounded-full bg-zinc-700" />
          <span className="flex items-center gap-1">
            <Smartphone className="h-3 w-3 text-zinc-400" /> iPhone 18 Pro
          </span>
        </div>
      </div>
    </aside>
  );
}
