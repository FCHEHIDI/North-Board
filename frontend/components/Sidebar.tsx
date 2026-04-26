"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

/**
 * Left navigation sidebar.
 * Active state driven by current pathname.
 * Items without a live implementation are rendered disabled.
 */

interface NavItem {
  label: string;
  href: string;
  badge?: string;
  badgeSeverity?: "negative" | "warning" | "positive";
  live?: boolean;
}

interface NavSection {
  group: string;
  items: NavItem[];
}

const NAV: NavSection[] = [
  {
    group: "Vue globale",
    items: [{ label: "Tableau de bord", href: "/dashboard", live: true }],
  },
  {
    group: "Opérations",
    items: [
      { label: "Trésorerie", href: "/treasury" },
      { label: "Clients (AR)", href: "/ar" },
      { label: "Fournisseurs (AP)", href: "/ap" },
    ],
  },
  {
    group: "Analyse",
    items: [
      { label: "Rapports financiers", href: "/reports" },
      { label: "Consolidation", href: "/consolidation" },
      { label: "Budget & Prévisions", href: "/budget" },
    ],
  },
  {
    group: "Conformité",
    items: [
      {
        label: "Taxes & TPS/TVQ",
        href: "/taxes",
        badge: "2",
        badgeSeverity: "negative",
      },
      { label: "Paramètres", href: "/settings" },
    ],
  },
];

/** Compass rose SVG mark — north point gold, other three navy */
function CompassRose() {
  return (
    <svg width="28" height="28" viewBox="0 0 30 30" fill="none" aria-hidden="true">
      <path d="M15 1 L18.5 13 L15 10.5 L11.5 13 Z" fill="#C8A84B" />
      <path d="M15 29 L18.5 17 L15 19.5 L11.5 17 Z" fill="#1C3050" />
      <path d="M29 15 L17 11.5 L19.5 15 L17 18.5 Z" fill="#1C3050" />
      <path d="M1 15 L13 11.5 L10.5 15 L13 18.5 Z" fill="#1C3050" />
      <rect
        x="13"
        y="13"
        width="4"
        height="4"
        transform="rotate(45 15 15)"
        fill="#C8A84B"
      />
    </svg>
  );
}

const BADGE_COLORS: Record<string, { bg: string; text: string }> = {
  negative: { bg: "rgba(248,113,113,0.12)", text: "#F87171" },
  warning:  { bg: "rgba(251,191,36,0.12)",  text: "#FBBF24" },
  positive: { bg: "rgba(52,211,153,0.12)",  text: "#34D399" },
};

interface NavLinkProps {
  item: NavItem;
  active: boolean;
}

function NavLink({ item, active }: NavLinkProps) {
  const baseClass =
    "flex items-center justify-between pl-[10px] pr-3 py-[7px] text-xs font-medium tracking-wide transition-colors border-l-2";

  if (!item.live) {
    return (
      <div
        className={`${baseClass} border-transparent text-nl-t4 cursor-not-allowed select-none`}
      >
        <span>{item.label}</span>
      </div>
    );
  }

  return (
    <Link
      href={item.href}
      className={
        active
          ? `${baseClass} border-nl-gold text-nl-gold`
          : `${baseClass} border-transparent text-nl-t3 hover:text-nl-t2 hover:bg-nl-elevated`
      }
      style={active ? { background: "rgba(200,168,75,0.10)" } : undefined}
    >
      <span>{item.label}</span>
      {item.badge && item.badgeSeverity && (
        <span
          className="text-[9px] font-bold px-1.5 py-0.5 leading-none"
          style={BADGE_COLORS[item.badgeSeverity]}
        >
          {item.badge}
        </span>
      )}
    </Link>
  );
}

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="flex flex-col w-56 flex-shrink-0 h-screen bg-nl-sidebar border-r border-nl-border overflow-hidden">
      {/* Logo + wordmark */}
      <div className="flex items-center gap-3 px-4 py-4 border-b border-nl-border flex-shrink-0">
        <CompassRose />
        <div>
          <div className="text-[13px] font-bold tracking-[0.08em] uppercase text-nl-t1">
            NorthLedger
          </div>
          <div className="text-[9px] tracking-[0.14em] uppercase text-nl-gold font-semibold mt-0.5">
            DAF Suite · CA
          </div>
        </div>
      </div>

      {/* Tenant selector */}
      <div className="px-3 py-2.5 border-b border-nl-border flex-shrink-0">
        <button
          type="button"
          className="w-full flex items-center gap-2 px-2 py-1.5 bg-nl-elevated border border-nl-border hover:border-nl-border-mid transition-colors text-left"
        >
          <div className="w-5 h-5 bg-nl-border-strong flex items-center justify-center text-[9px] font-bold text-nl-t2 flex-shrink-0">
            QB
          </div>
          <div className="flex-1 min-w-0">
            <div className="text-[10px] font-medium text-nl-t1 truncate">
              Les Industries Roy inc.
            </div>
            <div className="text-[9px] text-nl-t3">Québec · FR/EN</div>
          </div>
          <svg width="10" height="6" viewBox="0 0 10 6" fill="none" aria-hidden="true">
            <path d="M1 1L5 5L9 1" stroke="#4A6B8A" strokeWidth="1.2" strokeLinecap="square" />
          </svg>
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto py-2">
        {NAV.map((section) => (
          <div key={section.group} className="mb-2">
            <div className="px-3 pt-1 pb-0.5 text-[9px] font-semibold uppercase tracking-[0.14em] text-nl-t4">
              {section.group}
            </div>
            {section.items.map((item) => {
              const isActive =
                pathname === item.href ||
                (item.href !== "/" && pathname.startsWith(item.href + "/"));
              return (
                <NavLink key={item.href} item={item} active={isActive} />
              );
            })}
          </div>
        ))}
      </nav>

      {/* User footer */}
      <div className="px-3 py-3 border-t border-nl-border flex-shrink-0">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 bg-nl-border flex items-center justify-center text-[10px] font-bold text-nl-t2 flex-shrink-0">
            FA
          </div>
          <div className="min-w-0">
            <div className="text-[10px] font-medium text-nl-t1">Fares A.</div>
            <div className="text-[9px] text-nl-t3">Directeur financier</div>
          </div>
        </div>
      </div>
    </aside>
  );
}
