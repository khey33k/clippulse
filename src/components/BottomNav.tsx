import {
  CalendarClock,
  Clapperboard,
  Flame,
  Settings2,
  Sparkles,
} from "lucide-react";
import { AppTab } from "@/types/clip";

interface BottomNavProps {
  activeTab: AppTab;
  onChangeTab: (tab: AppTab) => void;
  clipCount: number;
  scheduledCount: number;
  isBackendOnline: boolean;
}

export function BottomNav({
  activeTab,
  onChangeTab,
  clipCount,
  scheduledCount,
  isBackendOnline,
}: BottomNavProps) {
  const items: Array<{
    id: AppTab;
    label: string;
    icon: typeof Sparkles;
    badge?: number;
    dot?: boolean;
  }> = [
    { id: "create", label: "Studio", icon: Sparkles },
    { id: "clips", label: "Clips", icon: Clapperboard, badge: clipCount },
    { id: "schedule", label: "Auto", icon: CalendarClock, badge: scheduledCount },
    { id: "trends", label: "Idées", icon: Flame },
    { id: "settings", label: "Moteur", icon: Settings2, dot: isBackendOnline },
  ];

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-0 z-40 px-3 pb-safe pt-2 lg:hidden">
      <nav
        aria-label="Navigation mobile"
        className="pointer-events-auto liquid-dock mx-auto flex max-w-md items-center justify-around rounded-[1.85rem] px-1.5 py-1.5"
      >
        {items.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onChangeTab(item.id)}
              className={`relative flex min-h-[48px] min-w-[60px] flex-col items-center justify-center gap-0.5 rounded-[1.25rem] px-2.5 py-1.5 transition-all duration-150 active:scale-92 ${
                active
                  ? "bg-white/[0.11] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.16)]"
                  : "text-zinc-400 hover:text-zinc-200"
              }`}
            >
              <div className="relative flex items-center justify-center">
                <Icon
                  className={`h-[18px] w-[18px] transition-transform duration-150 ${
                    active ? "scale-105 text-pulse-pink" : ""
                  }`}
                />
                {item.badge !== undefined && item.badge > 0 && (
                  <span className="absolute -right-2.5 -top-1.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-pulse-pink px-1 font-mono text-[9px] font-bold text-white shadow-sm">
                    {item.badge > 99 ? "99+" : item.badge}
                  </span>
                )}
                {item.dot !== undefined && (
                  <span
                    className={`absolute -right-1.5 -top-1 h-2 w-2 rounded-full ${
                      item.dot
                        ? "bg-emerald-400 shadow-[0_0_6px_#34d399]"
                        : "bg-amber-400"
                    }`}
                  />
                )}
              </div>
              <span
                className={`text-[10px] font-semibold tracking-tight ${
                  active ? "text-white" : "text-zinc-500"
                }`}
              >
                {item.label}
              </span>
            </button>
          );
        })}
      </nav>
    </div>
  );
}
