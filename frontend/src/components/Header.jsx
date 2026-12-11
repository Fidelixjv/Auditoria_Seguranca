import { Menu } from 'lucide-react';
import ImportPanel from './ImportPanel.jsx';

export default function Header({ title, subtitle, onMenu }) {
  return (
    <header className="sticky top-0 z-30 border-b border-ink-800/80 bg-ink-950/85 backdrop-blur">
      <div className="flex min-h-16 items-center gap-3 px-4 py-3 sm:px-6 lg:px-8">
        <button
          type="button"
          className="btn btn-ghost p-2 lg:hidden"
          onClick={onMenu}
          aria-label="Abrir menu"
        >
          <Menu size={20} />
        </button>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-lg font-semibold tracking-tight text-white sm:text-xl">
            {title}
          </h1>
          <p className="truncate text-xs text-slate-500 sm:text-[13px]">{subtitle}</p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <span className="hidden items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-300 sm:inline-flex">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
            API conectada
          </span>
          <ImportPanel />
        </div>
      </div>
    </header>
  );
}
