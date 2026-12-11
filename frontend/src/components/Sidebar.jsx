import { NavLink } from 'react-router-dom';
import {
  Activity,
  LayoutDashboard,
  ScrollText,
  ShieldAlert,
  ShieldCheck,
  X,
} from 'lucide-react';

const NAV_ITEMS = [
  { to: '/', label: 'Visão geral', icon: LayoutDashboard, end: true },
  { to: '/logs', label: 'Logs', icon: ScrollText },
  { to: '/audit', label: 'Auditoria', icon: ShieldAlert },
];

export default function Sidebar({ open, onClose }) {
  return (
    <>
      <div
        className={`fixed inset-0 z-40 bg-black/60 backdrop-blur-sm transition-opacity lg:hidden ${
          open ? 'opacity-100' : 'pointer-events-none opacity-0'
        }`}
        onClick={onClose}
        aria-hidden="true"
      />
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-ink-800 bg-ink-900/95 transition-transform duration-200 lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
        aria-label="Navegação principal"
      >
        <div className="flex h-16 items-center justify-between border-b border-ink-800 px-4">
          <div className="flex items-center gap-2.5">
            <span className="grid h-9 w-9 place-items-center rounded-lg bg-accent-500/15 text-accent-400 ring-1 ring-accent-500/30">
              <ShieldCheck size={20} />
            </span>
            <div>
              <p className="text-sm font-semibold tracking-tight text-white">Observa</p>
              <p className="text-[11px] text-slate-500">Logs &amp; Auditoria</p>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-ghost p-1.5 lg:hidden"
            onClick={onClose}
            aria-label="Fechar menu"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="flex-1 space-y-1 px-3 py-4">
          <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-600">
            Monitoramento
          </p>
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={onClose}
              className={({ isActive }) =>
                `nav-link ${isActive ? 'nav-link-active' : ''}`
              }
            >
              <item.icon size={18} />
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-ink-800 p-3">
          <div className="rounded-lg border border-ink-800 bg-ink-950/60 p-3">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-300">
              <Activity size={14} className="text-emerald-400" />
              Dados reais importados
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-slate-500">
              Todos os números vêm do arquivo JSONL.gz processado em streaming.
              Horários exibidos em UTC.
            </p>
          </div>
        </div>
      </aside>
    </>
  );
}
