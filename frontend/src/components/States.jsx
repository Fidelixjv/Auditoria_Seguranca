import { AlertTriangle, Inbox, Loader2, RefreshCw } from 'lucide-react';

export function LoadingBlock({ label = 'Carregando dados...', rows = 4 }) {
  return (
    <div className="card card-pad" aria-busy="true">
      <div className="mb-4 flex items-center gap-2 text-sm text-slate-400">
        <Loader2 size={16} className="animate-spin text-accent-400" />
        {label}
      </div>
      <div className="space-y-2.5">
        {Array.from({ length: rows }).map((_, index) => (
          <div
            key={index}
            className="skeleton h-3.5"
            style={{ width: `${92 - index * 9}%` }}
          />
        ))}
      </div>
    </div>
  );
}

export function ErrorBlock({ message, onRetry }) {
  return (
    <div className="card card-pad border-rose-500/30 bg-rose-950/20">
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 shrink-0 text-rose-400" size={18} />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-rose-200">
            Não foi possível carregar os dados
          </p>
          <p className="mt-1 break-words text-xs text-rose-300/80">{message}</p>
        </div>
        {onRetry && (
          <button type="button" className="btn shrink-0" onClick={onRetry}>
            <RefreshCw size={14} />
            Tentar novamente
          </button>
        )}
      </div>
    </div>
  );
}

export function EmptyBlock({ title, description }) {
  return (
    <div className="card card-pad flex flex-col items-center justify-center gap-2 py-14 text-center">
      <Inbox size={28} className="text-slate-600" />
      <p className="text-sm font-medium text-slate-300">{title}</p>
      {description && <p className="max-w-md text-xs text-slate-500">{description}</p>}
    </div>
  );
}
