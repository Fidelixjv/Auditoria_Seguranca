import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  Clock3,
  Copy,
  ExternalLink,
  GitBranch,
  ShoppingCart,
  X,
} from 'lucide-react';
import { api } from '../services/api.js';
import { useApi } from '../hooks/useApi.js';
import {
  formatDateTime,
  formatDuration,
  formatNumber,
  levelBadgeClass,
  statusTone,
} from '../utils/format.js';

function Timeline({ title, icon: Icon, items, emptyLabel }) {
  return (
    <section>
      <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
        <Icon size={14} />
        {title}
      </div>
      {items.length === 0 ? (
        <p className="rounded-lg border border-dashed border-ink-700 p-3 text-xs text-slate-500">
          {emptyLabel}
        </p>
      ) : (
        <ol className="relative space-y-2 border-l border-ink-700 pl-4">
          {items.map((item) => (
            <li key={item.id} className="relative">
              <span
                className={`absolute -left-[22px] top-1.5 h-2.5 w-2.5 rounded-full ring-4 ring-ink-900 ${
                  item.level === 'ERROR'
                    ? 'bg-rose-400'
                    : item.level === 'WARN'
                      ? 'bg-amber-400'
                      : 'bg-emerald-400'
                }`}
              />
              <div className="rounded-lg border border-ink-800 bg-ink-950/40 p-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-xs font-medium text-slate-200">{item.event}</p>
                  <span className={`mono ${statusTone(item.status)}`}>{item.status}</span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-500">
                  <span>{formatDateTime(item.timestamp)}</span>
                  <span>{item.service}</span>
                  <span>{item.method}</span>
                  <span>{formatDuration(item.duration_ms)}</span>
                </div>
                <p className="mono mt-1 truncate text-slate-500">{item.route}</p>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function Field({ label, value, mono = false }) {
  return (
    <div>
      <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
        {label}
      </p>
      <p className={`mt-0.5 break-words text-sm text-slate-200 ${mono ? 'mono' : ''}`}>
        {value ?? '—'}
      </p>
    </div>
  );
}

export default function LogDetailDrawer({ logId, onClose }) {
  const navigate = useNavigate();
  const { data, loading, error, reload } = useApi(
    (signal) => api.logDetail(logId, signal),
    [logId],
  );

  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const record = data?.record;
  const order = data?.order_summary;

  const openLogs = (params) => {
    const search = new URLSearchParams(params);
    navigate(`/logs?${search.toString()}`);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-[60] flex bg-black/70 backdrop-blur-sm">
      <div className="flex-1" onClick={onClose} aria-hidden="true" />
      <aside className="flex h-full w-full max-w-3xl flex-col border-l border-ink-700 bg-ink-900 shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-ink-800 p-4 sm:p-5">
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Detalhe do registro
            </p>
            <h2 className="mt-1 truncate text-base font-semibold text-white">
              {record ? record.event : `Registro #${logId}`}
            </h2>
            {record && (
              <p className="mt-1 text-xs text-slate-500">
                {formatDateTime(record.timestamp)} UTC · {record.service}
              </p>
            )}
          </div>
          <button
            type="button"
            className="btn btn-ghost p-1.5"
            onClick={onClose}
            aria-label="Fechar detalhe"
          >
            <X size={18} />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-4 sm:p-5">
          {loading && (
            <div className="space-y-3">
              <div className="skeleton h-20" />
              <div className="skeleton h-40" />
            </div>
          )}
          {error && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-950/20 p-3 text-xs text-rose-300">
              {error}
              <button type="button" className="btn ml-2 px-2 py-1" onClick={reload}>
                Tentar novamente
              </button>
            </div>
          )}

          {record && (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <span className={levelBadgeClass(record.level)}>{record.level}</span>
                <span className={`badge border-ink-700 bg-ink-800 ${statusTone(record.status)}`}>
                  HTTP {record.status}
                </span>
                <span className="badge border-ink-700 bg-ink-800 text-slate-300">
                  {formatDuration(record.duration_ms)}
                </span>
                <span className="badge border-ink-700 bg-ink-800 text-slate-300">
                  {record.method} {record.route}
                </span>
              </div>

              <div className="grid grid-cols-1 gap-3 rounded-lg border border-ink-800 bg-ink-950/40 p-3 sm:grid-cols-2">
                <Field label="Trace ID" value={record.trace_id} mono />
                <Field label="Span ID" value={record.span_id} mono />
                <Field label="Parent span" value={record.parent_span_id || '—'} mono />
                <Field label="Host" value={record.host} mono />
                <Field label="Usuário" value={record.user_id} mono />
                <Field label="IP (mascarado)" value={record.client_ip_masked} mono />
                <Field label="Chave do IP" value={record.ip_key} mono />
                <Field label="País" value={record.country} />
                <Field label="Ambiente" value={record.environment} />
                <Field label="User agent" value={record.user_agent} />
                <Field label="Pedido" value={record.order_id || '—'} mono />
                <Field
                  label="Valor do pedido"
                  value={record.order_value ? formatNumber(record.order_value) : '—'}
                />
              </div>

              {order && (
                <div className="rounded-lg border border-ink-800 bg-ink-950/40 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="flex items-center gap-2 text-xs font-semibold text-slate-200">
                      <ShoppingCart size={14} className="text-accent-400" />
                      Pedido {order.order_id}
                    </p>
                    <span
                      className={`badge ${
                        order.completed
                          ? 'badge-low'
                          : order.failed
                            ? 'badge-high'
                            : 'badge-medium'
                      }`}
                    >
                      {order.completed ? 'Concluído' : order.failed ? 'Falhou' : 'Em andamento'}
                    </span>
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-2 text-[11px] text-slate-500 sm:grid-cols-4">
                    <p>
                      Eventos: <span className="text-slate-300">{order.events}</span>
                    </p>
                    <p>
                      Valor:{' '}
                      <span className="text-slate-300">
                        {order.total_value ? formatNumber(order.total_value) : '—'}
                      </span>
                    </p>
                    <p>
                      Início:{' '}
                      <span className="text-slate-300">
                        {order.first_seen ? formatDateTime(order.first_seen) : '—'}
                      </span>
                    </p>
                    <p>
                      Fim:{' '}
                      <span className="text-slate-300">
                        {order.last_seen ? formatDateTime(order.last_seen) : '—'}
                      </span>
                    </p>
                  </div>
                </div>
              )}

              <Timeline
                title="Timeline do trace"
                icon={GitBranch}
                items={data.trace_timeline || []}
                emptyLabel="Nenhum outro evento compartilha este trace."
              />

              <Timeline
                title="Timeline do pedido"
                icon={Clock3}
                items={data.order_timeline || []}
                emptyLabel="Este registro não está associado a um pedido."
              />

              <div className="flex flex-wrap gap-2 border-t border-ink-800 pt-3">
                <button
                  type="button"
                  className="btn"
                  onClick={() => openLogs({ ip_key: record.ip_key })}
                >
                  <ExternalLink size={14} />
                  Logs deste IP
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => openLogs({ q: record.trace_id })}
                >
                  <Copy size={14} />
                  Logs deste trace
                </button>
                {record.order_id && (
                  <button
                    type="button"
                    className="btn"
                    onClick={() => openLogs({ q: record.order_id })}
                  >
                    <ArrowRight size={14} />
                    Logs deste pedido
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      </aside>
    </div>
  );
}
