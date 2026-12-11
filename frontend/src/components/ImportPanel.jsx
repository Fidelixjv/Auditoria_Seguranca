import { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  Loader2,
  RefreshCw,
  X,
} from 'lucide-react';
import { api } from '../services/api.js';
import {
  formatBytes,
  formatCompact,
  formatEta,
  formatNumber,
  formatPercent,
} from '../utils/format.js';

const RUNNING_STATES = ['pending', 'running', 'indexing'];

function statusLabel(status) {
  switch (status) {
    case 'running':
      return 'Importando';
    case 'indexing':
      return 'Criando índices e agregados';
    case 'completed':
      return 'Concluída';
    case 'failed':
      return 'Falhou';
    case 'pending':
      return 'Na fila';
    default:
      return 'Sem importação';
  }
}

export default function ImportPanel() {
  const [status, setStatus] = useState(null);
  const [open, setOpen] = useState(false);
  const [starting, setStarting] = useState(false);
  const [message, setMessage] = useState(null);
  const [pollError, setPollError] = useState(null);
  const previousStatus = useRef(null);

  useEffect(() => {
    let active = true;
    let timer = null;

    const poll = async () => {
      try {
        const data = await api.importStatus();
        if (!active) return;
        setStatus(data);
        setPollError(null);

        const previous = previousStatus.current;
        previousStatus.current = data.status;
        if (
          previous &&
          RUNNING_STATES.includes(previous) &&
          data.status === 'completed'
        ) {
          setTimeout(() => window.location.reload(), 900);
        }
      } catch (error) {
        if (active) setPollError(error.message);
      } finally {
        if (active) timer = setTimeout(poll, 2500);
      }
    };

    poll();
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, []);

  const running = status && RUNNING_STATES.includes(status.status);
  const progress = status?.progress_percent ?? 0;

  const pillText = !status
    ? 'Importação'
    : running
      ? status.status === 'indexing'
        ? 'Indexando'
        : `${formatPercent(progress, 1)}`
      : status.status === 'completed'
        ? `${formatCompact(status.logs_in_database)} registros`
        : status.status === 'failed'
          ? 'Falha na importação'
          : 'Importar dados';

  const startImport = async (reset) => {
    if (reset) {
      const confirmed = window.confirm(
        'Reprocessar do zero apaga a tabela de logs e reimporta o arquivo original. ' +
          'Os agregados também serão recalculados. Deseja continuar?',
      );
      if (!confirmed) return;
    }
    setStarting(true);
    setMessage(null);
    try {
      const response = await api.startImport({ force: true, reset });
      setStatus(response.job);
      if (!response.started) {
        setMessage(
          response.reason === 'already_imported'
            ? 'Este arquivo já foi importado. Use "Reprocessar do zero" se quiser reconstruir a base.'
            : `Importação não iniciada: ${response.reason || 'motivo desconhecido'}`,
        );
      }
    } catch (error) {
      setMessage(error.message);
    } finally {
      setStarting(false);
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={`btn px-2.5 py-1.5 text-xs ${
          status?.status === 'failed' ? 'border-rose-500/40 text-rose-300' : ''
        }`}
        title="Status e controle da importação"
      >
        {running ? (
          <Loader2 size={14} className="animate-spin text-accent-400" />
        ) : status?.status === 'completed' ? (
          <CheckCircle2 size={14} className="text-emerald-400" />
        ) : status?.status === 'failed' ? (
          <AlertTriangle size={14} className="text-rose-400" />
        ) : (
          <Database size={14} className="text-accent-400" />
        )}
        <span className="hidden sm:inline">{pillText}</span>
      </button>

      {open && (
        <div className="fixed inset-0 z-[60] flex items-end justify-center bg-black/70 p-0 backdrop-blur-sm sm:items-center sm:p-4">
          <div className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-t-2xl border border-ink-700 bg-ink-900 shadow-2xl sm:rounded-2xl">
            <div className="flex items-start justify-between gap-3 border-b border-ink-800 p-4 sm:p-5">
              <div>
                <h2 className="text-base font-semibold text-white">
                  Importação do arquivo de logs
                </h2>
                <p className="mt-1 text-xs text-slate-500">
                  Streaming gzip · lotes no SQLite · arquivo original preservado
                </p>
              </div>
              <button
                type="button"
                className="btn btn-ghost p-1.5"
                onClick={() => setOpen(false)}
                aria-label="Fechar painel de importação"
              >
                <X size={18} />
              </button>
            </div>

            <div className="space-y-4 p-4 sm:p-5">
              <div className="rounded-lg border border-ink-800 bg-ink-950/50 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs text-slate-400">
                    {status?.file_name || 'Nenhum arquivo importado ainda'}
                  </span>
                  <span
                    className={`badge ${
                      status?.status === 'completed'
                        ? 'badge-low'
                        : status?.status === 'failed'
                          ? 'badge-high'
                          : 'badge-medium'
                    }`}
                  >
                    {statusLabel(status?.status)}
                  </span>
                </div>

                <div className="mt-3 h-2 overflow-hidden rounded-full bg-ink-800">
                  <div
                    className={`h-full rounded-full transition-all ${
                      status?.status === 'failed' ? 'bg-rose-500' : 'bg-accent-500'
                    }`}
                    style={{ width: `${Math.min(100, Math.max(0, progress))}%` }}
                  />
                </div>
                <div className="mt-1.5 flex justify-between text-[11px] text-slate-500">
                  <span>{formatPercent(progress, 1)}</span>
                  <span>
                    {formatBytes(status?.processed_bytes || 0)} /{' '}
                    {formatBytes(status?.total_bytes || 0)}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {[
                  ['Lidos', status?.read_count],
                  ['Importados', status?.imported_count],
                  ['Ignorados', status?.ignored_count],
                  ['Inválidos', status?.invalid_count],
                ].map(([label, value]) => (
                  <div
                    key={label}
                    className="rounded-lg border border-ink-800 bg-ink-950/40 p-2.5"
                  >
                    <p className="text-[10px] uppercase tracking-wider text-slate-500">
                      {label}
                    </p>
                    <p className="mt-0.5 text-sm font-semibold text-slate-200">
                      {formatNumber(value || 0)}
                    </p>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-[11px] text-slate-500 sm:grid-cols-3">
                <p>
                  Registros no banco:{' '}
                  <span className="text-slate-300">
                    {formatNumber(status?.logs_in_database || 0)}
                  </span>
                </p>
                <p>
                  Velocidade:{' '}
                  <span className="text-slate-300">
                    {formatNumber(Math.round(status?.records_per_second || 0))} reg/s
                  </span>
                </p>
                <p>
                  ETA: <span className="text-slate-300">{formatEta(status?.eta_seconds)}</span>
                </p>
                <p>
                  Duração:{' '}
                  <span className="text-slate-300">
                    {status?.duration_seconds != null
                      ? `${formatNumber(Math.round(status.duration_seconds))} s`
                      : '—'}
                  </span>
                </p>
                <p>
                  Início:{' '}
                  <span className="text-slate-300">
                    {status?.started_at ? status.started_at.replace('T', ' ').slice(0, 19) : '—'}
                  </span>
                </p>
                <p>
                  Fim:{' '}
                  <span className="text-slate-300">
                    {status?.finished_at ? status.finished_at.replace('T', ' ').slice(0, 19) : '—'}
                  </span>
                </p>
              </div>

              {status?.error_message && (
                <div className="rounded-lg border border-rose-500/30 bg-rose-950/30 p-3 text-xs text-rose-200">
                  <p className="font-medium">Erro registrado</p>
                  <p className="mt-1 break-words text-rose-300/80">{status.error_message}</p>
                </div>
              )}

              {status?.invalid_samples?.length > 0 && (
                <div className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-3 text-xs text-amber-200">
                  <p className="font-medium">Amostras de linhas inválidas</p>
                  <ul className="mt-1.5 space-y-1 text-amber-300/80">
                    {status.invalid_samples.slice(0, 3).map((sample) => (
                      <li key={sample.line} className="break-words">
                        Linha {sample.line}: {sample.error}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {message && (
                <p className="rounded-lg border border-ink-700 bg-ink-950/60 p-3 text-xs text-slate-300">
                  {message}
                </p>
              )}
              {pollError && (
                <p className="rounded-lg border border-rose-500/30 bg-rose-950/20 p-3 text-xs text-rose-300">
                  Não foi possível consultar o status: {pollError}
                </p>
              )}

              <div className="flex flex-col gap-2 sm:flex-row sm:justify-end">
                {running ? (
                  <span className="inline-flex items-center gap-2 text-xs text-slate-400">
                    <Loader2 size={14} className="animate-spin text-accent-400" />
                    A base é atualizada automaticamente ao concluir.
                  </span>
                ) : (
                  <>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => startImport(true)}
                      disabled={starting}
                    >
                      <RefreshCw size={14} />
                      Reprocessar do zero
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => startImport(false)}
                      disabled={starting}
                    >
                      {starting ? (
                        <Loader2 size={14} className="animate-spin" />
                      ) : (
                        <Database size={14} />
                      )}
                      {status?.status === 'completed' ? 'Reimportar (idempotente)' : 'Importar dados'}
                    </button>
                  </>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
