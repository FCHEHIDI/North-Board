import Link from "next/link";

/** Landing page — minimal NorthLedger splash */
export default function HomePage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-nl-base p-8">
      {/* Compass rose logo */}
      <div className="mb-8 flex flex-col items-center gap-4">
        <svg width="56" height="56" viewBox="0 0 30 30" fill="none" aria-hidden="true">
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

        <div className="text-center">
          <h1 className="text-2xl font-bold tracking-[0.1em] uppercase text-nl-t1">
            NorthLedger
          </h1>
          <p className="text-[10px] tracking-[0.14em] uppercase text-nl-gold font-semibold mt-1">
            DAF Suite · CA
          </p>
        </div>
      </div>

      <p className="text-nl-t3 text-sm mb-10 text-center max-w-xs leading-relaxed">
        Gestion financière multi-province pour les PME québécoises et ontariennes
      </p>

      <div className="flex gap-3">
        <Link
          href="/dashboard"
          className="px-6 py-2.5 bg-nl-gold text-nl-base font-semibold text-sm tracking-wide hover:bg-nl-gold-hover transition-colors"
        >
          Tableau de bord →
        </Link>
        <Link
          href="/api/docs"
          className="px-6 py-2.5 border border-nl-border-strong text-nl-t3 text-sm hover:border-nl-border-mid hover:text-nl-t2 transition-colors"
        >
          API Docs
        </Link>
      </div>

      {/* Version badge */}
      <div className="absolute bottom-6 text-[9px] tracking-[0.12em] uppercase text-nl-t4 font-medium">
        v0.1.0 · Alpha
      </div>
    </main>
  );
}

