import { Sidebar } from "@/components/Sidebar";
import { DataTicker } from "@/components/DataTicker";

/**
 * Dashboard shell layout — wraps all /dashboard/* pages.
 *
 * Structure:
 *   ┌─────────┬──────────────────────────────────┐
 *   │         │ [DataTicker — top strip]          │
 *   │ Sidebar │──────────────────────────────────│
 *   │         │ [children — page content]        │
 *   └─────────┴──────────────────────────────────┘
 */
export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="flex h-screen overflow-hidden bg-nl-base">
      {/* Left navigation */}
      <Sidebar />

      {/* Right column: ticker strip + scrollable content */}
      <div className="flex flex-1 flex-col min-w-0 overflow-hidden">
        <DataTicker />
        <div className="flex-1 overflow-y-auto">{children}</div>
      </div>
    </div>
  );
}
