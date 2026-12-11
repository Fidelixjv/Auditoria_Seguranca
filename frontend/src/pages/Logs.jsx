import { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  ArrowDownAZ,
  ArrowUpAZ,
  Filter,
  RefreshCw,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { api } from '../services/api.js';
import { useApi, useDebouncedValue } from '../hooks/useApi.js';
import {
  formatDateTime,
  formatDuration,
  formatNumber,
  levelBadgeClass,
  statusTone,
} from '../utils/format.js';
import Pagination from '../components/Pagination.jsx';
import LogDetailDrawer from '../components/LogDetailDrawer.jsx';
import { EmptyBlock, ErrorBlock } from '../components/States.jsx';

const SORT_FIELDS = {
  timestamp: 'Data/hora',
  duration: 'Duração',
  status: 'Status',
};

function FilterSelect({ label, value, onChange, options, allLabel }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      <select className="select" value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">{allLabel}</option>
        {options.map((item) => (
          <option key={item.value} value={item.value}>
            {item.value}
          </option>
        ))}
      </select>
    </label>
  );
}

export default function Logs() {
  const [searchParams, setSearchParams] = useSearchParams();
  const params = useMemo(
    () => Object.fromEntries(searchParams.entries()),
    [searchParams],
  );

  const update = useCallback(
    (changes, { resetPage = true } = {}) => {
      setSearchParams(
        (previous) => {
          const next = new URLSearchParams(previous);
          Object.entries(changes).forEach(([key, value]) => {
            if (value === '' || value === null || value === undefined) {
              next.delete(key);
            } else {
              next.set(key, String(value));
            }
          });
          if (resetPage && !('page' in changes)) next.set('page', '1');
          return next;
        },
        { replace: true },
      );
    },
    [setSearchParams],
  );

  const [search, setSearch] = useState(params.q || '');
  const [showFilters, setShowFilters] = useState(true);
  const [selectedId, setSelectedId] = useState(() => {
    const value = Number(params.record);
    return Number.isFinite(value) && value > 0 ? value : null;
  });
  const debouncedSearch = useDebouncedValue(search, 450);

  useEffect(() => {
    setSearch(params.q || '');
  }, [params.q]);

  useEffect(() => {
    const current = params.q || '';
    if (debouncedSearch === current) return;
    update({ q: debouncedSearch, page: 1 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedSearch]);

  const page = Number(params.page) || 1;
  const pageSize = Number(params.page_size) || 50;
  const sort = params.sort || 'timestamp';
  const order = params.order || 'desc';

  const query = {
    page,
    page_size: pageSize,
    q: params.q,
    level: params.level,
    service: params.service,
    status: params.status,
    event: params.event,
    country: params.country,
    method: params.method,
    ip_key: params.ip_key,
    from: params.from,
    to: params.to,
    sort,
    order,
  };

  const meta = useApi((signal) => api.logsMeta(signal), []);
  const queryKey = JSON.stringify(query);
  const { data, loading, error, reload } = useApi(
    (signal) => api.logs(query, signal),
    [queryKey],
  );

  const hasFilters = Boolean(
    params.q ||
      params.level ||
      params.service ||
      params.status ||
      params.event ||
      params.country ||
      params.method ||
      params.ip_key ||
      params.from ||
      params.to,
  );

  const clearFilters = () => {
    setSearch('');
    setSearchParams({}, { replace: true });
  };

  const openDetail = (id) => {
    setSelectedId(id);
    const next = new URLSearchParams(searchParams);
    next.set('record', String(id));
    setSearchParams(next, { replace: true });
  };

  const closeDetail = () => {
    setSelectedId(null);
    const next = new URLSearchParams(searchParams);
    next.delete('record');
    setSearchParams(next, { replace: true });
  };

  const toggleSort = (field) => {
    if (sort === field) {
      update({ sort: field, order: order === 'asc' ? 'desc' : 'asc' });
    } else {
      update({ sort: field, order: field === 'timestamp' ? 'desc' : 'desc' });
    }
  };

  const items = data?.items || [];

  return (
    <div className="space-y-4">
      <div className="card p-3 sm:p-4">
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <div className="relative flex-1">
              <Search
                size={16}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
              />
              <input
                type="search"
                className="input pl-9"
                placeholder="Buscar por trace, pedido, usuário, rota, evento ou IP..."
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                aria-label="Busca textual"
              />
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                className={`btn ${showFilters ? 'border-accent-500/50 text-accent-300' : ''}`}
                onClick={() => setShowFilters((value) => !value)}
                aria-expanded={showFilters}
              >
                <SlidersHorizontal size={15} />
                Filtros
              </button>
              <button
                type="button"
                className="btn"
                onClick={reload}
                disabled={loading}
                aria-label="Recarregar registros"
              >
                <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
                <span className="hidden sm:inline">Atualizar</span>
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
            <span>
              Ordenar por:{' '}
              <span className="text-slate-300">{SORT_FIELDS[sort] || sort}</span>
            </span>
            <button
              type="button"
              className="btn px-2 py-1 text-[11px]"
              onClick={() => update({ order: order === 'asc' ? 'desc' : 'asc' })}
            >
              {order === 'asc' ? <ArrowUpAZ size={13} /> : <ArrowDownAZ size={13} />}
              {order === 'asc' ? 'Crescente' : 'Decrescente'}
            </button>
            {hasFilters && (
              <button type="button" className="btn btn-danger px-2 py-1 text-[11px]" onClick={clearFilters}>
                <X size={13} />
                Limpar filtros
              </button>
            )}
          </div>
        </div>

        {showFilters && (
          <div className="mt-4 grid grid-cols-1 gap-3 border-t border-ink-800 pt-4 sm:grid-cols-2 lg:grid-cols-4">
            <FilterSelect
              label="Nível"
              value={params.level || ''}
              allLabel="Todos os níveis"
              options={meta.data?.levels || []}
              onChange={(value) => update({ level: value })}
            />
            <FilterSelect
              label="Serviço"
              value={params.service || ''}
              allLabel="Todos os serviços"
              options={meta.data?.services || []}
              onChange={(value) => update({ service: value })}
            />
            <FilterSelect
              label="Status HTTP"
              value={params.status || ''}
              allLabel="Todos os status"
              options={meta.data?.statuses || []}
              onChange={(value) => update({ status: value })}
            />
            <FilterSelect
              label="Evento"
              value={params.event || ''}
              allLabel="Todos os eventos"
              options={meta.data?.events || []}
              onChange={(value) => update({ event: value })}
            />
            <label className="block">
              <span className="label">De (UTC)</span>
              <input
                type="datetime-local"
                className="input"
                value={(params.from || '').slice(0, 16)}
                onChange={(event) =>
                  update({ from: event.target.value ? `${event.target.value}:00Z` : '' })
                }
              />
            </label>
            <label className="block">
              <span className="label">Até (UTC)</span>
              <input
                type="datetime-local"
                className="input"
                value={(params.to || '').slice(0, 16)}
                onChange={(event) =>
                  update({ to: event.target.value ? `${event.target.value}:00Z` : '' })
                }
              />
            </label>
            <label className="block">
              <span className="label">Por página</span>
              <select
                className="select"
                value={pageSize}
                onChange={(event) => update({ page_size: event.target.value })}
              >
                {[25, 50, 100, 200].map((size) => (
                  <option key={size} value={size}>
                    {size} registros
                  </option>
                ))}
              </select>
            </label>
            <div className="flex items-end">
              <div className="w-full rounded-lg border border-ink-800 bg-ink-950/50 px-3 py-2 text-[11px] text-slate-500">
                <Filter size={12} className="mr-1 inline" />
                Exibindo {formatNumber(items.length)} de {formatNumber(data?.total || 0)}
              </div>
            </div>
          </div>
        )}

        {params.ip_key && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <span className="badge border-accent-500/30 bg-accent-500/10 text-accent-300">
              IP (chave) {params.ip_key}
            </span>
            <button
              type="button"
              className="btn px-2 py-1 text-[11px]"
              onClick={() => update({ ip_key: '', page: 1 })}
            >
              <X size={12} />
              Remover
            </button>
          </div>
        )}
      </div>

      {error && <ErrorBlock message={error} onRetry={reload} />}

      {!error && (
        <div className="card overflow-hidden">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>
                    <button type="button" className="inline-flex items-center gap-1 hover:text-slate-200" onClick={() => toggleSort('timestamp')}>
                      Data/hora (UTC)
                      {sort === 'timestamp' && (order === 'asc' ? '↑' : '↓')}
                    </button>
                  </th>
                  <th>Nível</th>
                  <th>Serviço</th>
                  <th>Método</th>
                  <th>Rota</th>
                  <th>
                    <button type="button" className="inline-flex items-center gap-1 hover:text-slate-200" onClick={() => toggleSort('status')}>
                      Status
                      {sort === 'status' && (order === 'asc' ? '↑' : '↓')}
                    </button>
                  </th>
                  <th>
                    <button type="button" className="inline-flex items-center gap-1 hover:text-slate-200" onClick={() => toggleSort('duration')}>
                      Duração
                      {sort === 'duration' && (order === 'asc' ? '↑' : '↓')}
                    </button>
                  </th>
                  <th>Usuário</th>
                  <th>IP (mascarado)</th>
                  <th>Evento</th>
                  <th>Pedido</th>
                </tr>
              </thead>
              <tbody>
                {loading &&
                  Array.from({ length: 8 }).map((_, index) => (
                    <tr key={`skeleton-${index}`}>
                      {Array.from({ length: 11 }).map((__, cell) => (
                        <td key={cell}>
                          <div className="skeleton h-3.5 w-full max-w-[120px]" />
                        </td>
                      ))}
                    </tr>
                  ))}
                {!loading &&
                  items.map((item) => (
                    <tr
                      key={item.id}
                      onClick={() => openDetail(item.id)}
                      tabIndex={0}
                      onKeyDown={(event) => {
                        if (event.key === 'Enter' || event.key === ' ') {
                          event.preventDefault();
                          openDetail(item.id);
                        }
                      }}
                    >
                      <td className="mono text-slate-400">{formatDateTime(item.timestamp)}</td>
                      <td>
                        <span className={levelBadgeClass(item.level)}>{item.level}</span>
                      </td>
                      <td className="text-slate-200">{item.service}</td>
                      <td className="mono text-slate-400">{item.method}</td>
                      <td className="max-w-[280px] truncate text-slate-400" title={item.route}>
                        {item.route}
                      </td>
                      <td className={`mono font-semibold ${statusTone(item.status)}`}>{item.status}</td>
                      <td className="mono text-slate-300">{formatDuration(item.duration_ms)}</td>
                      <td className="mono text-slate-400" title={item.user_id}>
                        {item.user_id}
                      </td>
                      <td className="mono text-slate-500" title={item.ip_key}>
                        {item.client_ip_masked}
                      </td>
                      <td className="max-w-[200px] truncate text-slate-300" title={item.event}>
                        {item.event}
                      </td>
                      <td className="mono text-slate-500">{item.order_id || '—'}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>

          {!loading && items.length === 0 && (
            <div className="p-4">
              <EmptyBlock
                title="Nenhum registro encontrado"
                description="Ajuste a busca ou remova alguns filtros para ampliar o resultado."
              />
            </div>
          )}

          <Pagination
            page={page}
            pages={data?.pages || 0}
            total={data?.total || 0}
            pageSize={pageSize}
            onChange={(nextPage) => update({ page: nextPage }, { resetPage: false })}
          />
        </div>
      )}

      <p className="px-1 text-[11px] leading-relaxed text-slate-600">
        A busca textual reconhece trace/span, pedido, usuário, IP ou termos parciais em campos
        indexados. O IP completo permanece apenas no banco; a interface mostra a versão mascarada
        e uma chave estável com salt. Horários em UTC.
      </p>

      {selectedId && <LogDetailDrawer logId={selectedId} onClose={closeDetail} />}
    </div>
  );
}
