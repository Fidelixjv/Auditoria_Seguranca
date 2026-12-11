import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ChevronDown,
  ExternalLink,
  Fingerprint,
  Gauge,
  Info,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  ShieldX,
  Users,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api.js';
import { useApi, useDebouncedValue } from '../hooks/useApi.js';
import {
  formatBucket,
  formatCompact,
  formatDateTime,
  formatNumber,
  formatShortDateTime,
  severityBadgeClass,
  typeLabel,
} from '../utils/format.js';
import StatCard from '../components/StatCard.jsx';
import ChartCard from '../components/ChartCard.jsx';
import Pagination from '../components/Pagination.jsx';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/States.jsx';

const TYPE_COLORS = {
  coordinated_activity: '#f87171',
  credential_abuse: '#fb7185',
  blocked_scan: '#fbbf24',
  rate_limit_abuse: '#f59e0b',
  request_burst: '#38bdf8',
  payment_failure_peak: '#a78bfa',
  service_error_peak: '#22d3ee',
  stock_order_failure: '#34d399',
  order_integrity: '#f472b6',
};

const SEVERITY_ORDER = [
  ['high', 'Alta'],
  ['medium', 'Média'],
  ['low', 'Baixa'],
  ['info', 'Informativa'],
];

const CRITERIA_LABELS = {
  auth_fail_min_episode: 'Falhas 401 por episódio',
  blocked_min_episode: 'Bloqueios 403 por episódio',
  rate_limit_min_episode: 'Respostas 429 por episódio',
  burst_min_requests_per_minute: 'Pico de requisições por minuto',
  episode_gap_minutes: 'Intervalo entre episódios (min)',
  coordination_window_minutes: 'Janela de coordenação (min)',
  coordination_min_ips: 'IPs mínimos por campanha',
  error_window_minutes: 'Janela de análise de erros (min)',
  error_sigma: 'Desvio-padrão para picos (σ)',
  error_min_count: 'Mínimo de erros 5xx por janela',
  payment_min_count: 'Mínimo de falhas de pagamento',
  stock_min_count: 'Mínimo de rejeições de estoque',
  order_grace_minutes: 'Carência de pedido (min)',
};

const tooltipStyle = {
  backgroundColor: '#0d1628',
  border: '1px solid #24395a',
  borderRadius: '10px',
  fontSize: '12px',
  color: '#e2e8f0',
  boxShadow: '0 12px 32px -12px rgba(0,0,0,0.8)',
};

const axisProps = {
  tick: { fill: '#64748b', fontSize: 11 },
  tickLine: false,
  axisLine: false,
};

function FindingCard({ finding, open, onToggle }) {
  const primaryType = finding.type;
  const period =
    finding.first_seen === finding.last_seen
      ? formatDateTime(finding.first_seen)
      : `${formatDateTime(finding.first_seen)} → ${formatDateTime(finding.last_seen)}`;

  return (
    <article className="rounded-xl border border-ink-700/70 bg-ink-900/70">
      <button
        type="button"
        className="flex w-full items-start gap-3 p-4 text-left transition hover:bg-ink-800/40"
        onClick={onToggle}
        aria-expanded={open}
      >
        <span
          className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full"
          style={{ background: TYPE_COLORS[primaryType] || '#64748b' }}
        />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className={severityBadgeClass(finding.severity)}>
              {SEVERITY_ORDER.find(([key]) => key === finding.severity)?.[1] || finding.severity}
            </span>
            {finding.types.slice(0, 3).map((type) => (
              <span key={type} className="badge border-ink-700 bg-ink-800 text-slate-400">
                {typeLabel(type)}
              </span>
            ))}
            {finding.types.length > 3 && (
              <span className="badge border-ink-700 bg-ink-800 text-slate-500">
                +{finding.types.length - 3}
              </span>
            )}
          </div>
          <h3 className="mt-1.5 text-sm font-semibold text-slate-100">{finding.title}</h3>
          <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-slate-500">
            <span className="inline-flex items-center gap-1">
              <Activity size={12} />
              {formatNumber(finding.event_count)} eventos
            </span>
            {finding.ip_count > 0 && (
              <span className="inline-flex items-center gap-1">
                <Fingerprint size={12} />
                {formatNumber(finding.ip_count)} IP(s)
              </span>
            )}
            {finding.user_count > 0 && (
              <span className="inline-flex items-center gap-1">
                <Users size={12} />
                {formatNumber(finding.user_count)} usuário(s)
              </span>
            )}
            <span>{period} UTC</span>
          </div>
          {finding.services.length > 0 && (
            <p className="mt-1 truncate text-[11px] text-slate-500">
              Serviços: <span className="text-slate-400">{finding.services.join(', ')}</span>
            </p>
          )}
        </div>
        <ChevronDown
          size={18}
          className={`mt-1 shrink-0 text-slate-500 transition-transform ${open ? 'rotate-180' : ''}`}
        />
      </button>

      {open && (
        <div className="space-y-4 border-t border-ink-800 p-4">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                Justificativa
              </p>
              <p className="mt-1 text-xs leading-relaxed text-slate-300">{finding.justification}</p>
            </div>
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                Recomendação de investigação
              </p>
              <p className="mt-1 text-xs leading-relaxed text-slate-300">{finding.recommendation}</p>
            </div>
          </div>

          {finding.signals.length > 0 && (
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                Sinais observados
              </p>
              <ul className="mt-1.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                {finding.signals.map((signal, index) => (
                  <li
                    key={`${signal.type}-${index}`}
                    className="rounded-lg border border-ink-800 bg-ink-950/40 px-3 py-2 text-[11px]"
                  >
                    <span className="font-medium text-slate-200">{typeLabel(signal.type)}</span>
                    <span className="ml-2 text-slate-500">{formatNumber(signal.count)}</span>
                    <p className="mt-0.5 text-slate-500">{signal.description}</p>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {finding.ips.length > 0 && (
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                IPs envolvidos (mascarados)
              </p>
              <div className="mt-1.5 overflow-x-auto rounded-lg border border-ink-800">
                <table className="w-full min-w-[720px] border-collapse text-left text-[11px]">
                  <thead>
                    <tr className="bg-ink-950/60 text-slate-500">
                      <th className="px-3 py-2 font-semibold">IP</th>
                      <th className="px-3 py-2 font-semibold">País</th>
                      <th className="px-3 py-2 font-semibold">Eventos</th>
                      <th className="px-3 py-2 font-semibold">401</th>
                      <th className="px-3 py-2 font-semibold">403</th>
                      <th className="px-3 py-2 font-semibold">429</th>
                      <th className="px-3 py-2 font-semibold">Máx/min</th>
                      <th className="px-3 py-2 font-semibold">Janela (UTC)</th>
                      <th className="px-3 py-2 font-semibold">Ações</th>
                    </tr>
                  </thead>
                  <tbody>
                    {finding.ips.map((ip) => (
                      <tr key={ip.ip_key} className="border-t border-ink-800/70">
                        <td className="px-3 py-2">
                          <p className="mono text-slate-200">{ip.ip_masked}</p>
                          <p className="mono text-[10px] text-slate-600">{ip.ip_key}</p>
                        </td>
                        <td className="px-3 py-2 text-slate-400">{ip.country || '—'}</td>
                        <td className="px-3 py-2 text-slate-300">{formatNumber(ip.event_count)}</td>
                        <td className="px-3 py-2 text-slate-400">{formatNumber(ip.auth_failures)}</td>
                        <td className="px-3 py-2 text-slate-400">{formatNumber(ip.blocked_requests)}</td>
                        <td className="px-3 py-2 text-slate-400">{formatNumber(ip.rate_limited)}</td>
                        <td className="px-3 py-2 text-slate-400">
                          {formatNumber(ip.max_requests_per_minute)}
                        </td>
                        <td className="px-3 py-2 text-slate-500">
                          {formatShortDateTime(ip.first_seen)} → {formatShortDateTime(ip.last_seen)}
                        </td>
                        <td className="px-3 py-2">
                          <Link
                            to={`/logs?ip_key=${encodeURIComponent(ip.ip_key)}`}
                            className="inline-flex items-center gap-1 text-accent-400 hover:text-accent-300"
                          >
                            Ver logs
                            <ExternalLink size={11} />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 text-[11px] sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <p className="font-semibold uppercase tracking-wider text-slate-500">Rotas</p>
              <ul className="mt-1 space-y-0.5 text-slate-400">
                {finding.routes.length > 0 ? (
                  finding.routes.map((route) => (
                    <li key={route} className="mono truncate" title={route}>
                      {route}
                    </li>
                  ))
                ) : (
                  <li className="text-slate-600">—</li>
                )}
              </ul>
            </div>
            <div>
              <p className="font-semibold uppercase tracking-wider text-slate-500">User agents</p>
              <ul className="mt-1 space-y-0.5 text-slate-400">
                {finding.user_agents.length > 0 ? (
                  finding.user_agents.map((agent) => (
                    <li key={agent} className="truncate" title={agent}>
                      {agent}
                    </li>
                  ))
                ) : (
                  <li className="text-slate-600">—</li>
                )}
              </ul>
            </div>
            <div>
              <p className="font-semibold uppercase tracking-wider text-slate-500">Países</p>
              <p className="mt-1 text-slate-400">
                {finding.countries.length > 0 ? finding.countries.join(', ') : '—'}
              </p>
            </div>
            <div>
              <p className="font-semibold uppercase tracking-wider text-slate-500">
                Usuários de exemplo
              </p>
              <p className="mono mt-1 break-all text-slate-400">
                {finding.sample_users.length > 0 ? finding.sample_users.join(', ') : '—'}
              </p>
            </div>
          </div>

          {finding.related_log_ids.length > 0 && (
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                Registros relacionados
              </p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {finding.related_log_ids.map((id) => (
                  <Link
                    key={id}
                    to={`/logs?record=${id}`}
                    className="mono rounded-md border border-ink-700 bg-ink-950/60 px-2 py-1 text-[11px] text-accent-400 hover:border-accent-500/50 hover:text-accent-300"
                  >
                    #{id}
                  </Link>
                ))}
              </div>
            </div>
          )}

          <p className="border-t border-ink-800 pt-2 text-[10px] leading-relaxed text-slate-600">
            Este é um achado heurístico derivado dos registros importados. Ele não afirma que houve
            ataque, fraude ou incidente confirmado; a validação depende de investigação humana.
          </p>
        </div>
      )}
    </article>
  );
}

export default function Audit() {
  const summary = useApi((signal) => api.auditSummary({}, signal), []);
  const [type, setType] = useState('');
  const [severity, setSeverity] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState(() => new Set());
  const debouncedSearch = useDebouncedValue(search, 450);

  useEffect(() => {
    setPage(1);
  }, [type, severity, debouncedSearch]);

  const events = useApi(
    (signal) =>
      api.auditEvents(
        {
          page,
          page_size: 10,
          type: type || null,
          severity: severity || null,
          q: debouncedSearch || null,
        },
        signal,
      ),
    [page, type, severity, debouncedSearch],
  );

  const toggle = (id) => {
    setExpanded((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const data = summary.data;
  const loading = summary.loading && !data;

  const timeline = data?.timeline || [];
  const typeData = useMemo(
    () =>
      Object.entries(data?.by_type || {})
        .map(([name, count]) => ({ name, count }))
        .sort((a, b) => b.count - a.count),
    [data],
  );

  if (summary.error) {
    return <ErrorBlock message={summary.error} onRetry={summary.reload} />;
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-3 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <div key={index} className="card card-pad">
              <div className="skeleton h-3 w-24" />
              <div className="skeleton mt-3 h-7 w-20" />
            </div>
          ))}
        </div>
        <LoadingBlock label="Executando regras de auditoria sobre os dados..." rows={6} />
      </div>
    );
  }

  if (data && data.total_findings === 0 && !events.loading) {
    return (
      <div className="space-y-4">
        <div className="card card-pad flex items-start gap-3 border-emerald-500/30 bg-emerald-950/10">
          <ShieldCheck className="mt-0.5 shrink-0 text-emerald-400" size={20} />
          <div>
            <p className="text-sm font-medium text-emerald-200">
              Nenhum evento suspeito com os critérios atuais
            </p>
            <p className="mt-1 text-xs text-emerald-300/80">
              As regras configuradas não encontraram concentrações que mereçam investigação neste
              conjunto de dados. Isso não é uma garantia de ausência de incidentes.
            </p>
          </div>
        </div>
      </div>
    );
  }

  const items = events.data?.items || [];

  return (
    <div className="space-y-4">
      <div className="card card-pad border-sky-500/20 bg-sky-950/10">
        <div className="flex items-start gap-3">
          <Info className="mt-0.5 shrink-0 text-sky-400" size={18} />
          <p className="text-xs leading-relaxed text-slate-300">
            A auditoria destaca <strong className="text-slate-100">eventos suspeitos</strong> que
            merecem investigação humana, com base em critérios documentados e ajustáveis. Nenhuma
            atividade é rotulada automaticamente como ataque ou fraude. Período analisado:{' '}
            {formatDateTime(data?.period_start)} → {formatDateTime(data?.period_end)} (UTC).
          </p>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        <StatCard
          label="Achados"
          value={formatNumber(data?.total_findings)}
          hint={`${formatNumber(data?.by_severity?.high)} de severidade alta`}
          icon={ShieldAlert}
          tone="error"
        />
        <StatCard
          label="IPs suspeitos"
          value={formatNumber(data?.suspicious_ips)}
          hint="Presentes em campanhas"
          icon={Fingerprint}
          tone="warn"
        />
        <StatCard
          label="Falhas 401"
          value={formatNumber(data?.auth_failures)}
          hint="Possível abuso de credenciais"
          icon={ShieldX}
          tone="error"
        />
        <StatCard
          label="Bloqueios 403"
          value={formatNumber(data?.blocked_requests)}
          hint="Bloqueios de WAF"
          icon={ShieldCheck}
          tone="warn"
        />
        <StatCard
          label="Limites 429"
          value={formatNumber(data?.rate_limited)}
          hint="Respostas de rate limit"
          icon={Gauge}
          tone="info"
        />
        <StatCard
          label="Picos de pagamento"
          value={formatNumber(data?.payment_peaks)}
          hint="Falhas de pagamento por janela"
          icon={AlertTriangle}
          tone="accent"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <ChartCard
          title="Achados ao longo do tempo"
          subtitle="Quantidade de achados agrupada por hora (UTC)"
        >
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={timeline}>
              <defs>
                <linearGradient id="auditFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#fb7185" stopOpacity={0.4} />
                  <stop offset="100%" stopColor="#fb7185" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="#1a2a45" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="bucket"
                {...axisProps}
                tickFormatter={(value) => formatBucket(value, 'hour')}
                minTickGap={20}
              />
              <YAxis {...axisProps} width={36} allowDecimals={false} />
              <Tooltip
                contentStyle={tooltipStyle}
                labelFormatter={(value) => `${formatBucket(value, 'hour')} UTC`}
                formatter={(value) => [formatNumber(value), 'Achados']}
              />
              <Area
                type="monotone"
                dataKey="count"
                stroke="#fb7185"
                strokeWidth={2}
                fill="url(#auditFill)"
              />
            </AreaChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard
          title="Achados por tipo"
          subtitle="Um mesmo achado pode conter mais de um sinal"
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={typeData} layout="vertical" margin={{ left: 8, right: 20 }}>
              <CartesianGrid stroke="#1a2a45" strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" {...axisProps} allowDecimals={false} />
              <YAxis
                type="category"
                dataKey="name"
                {...axisProps}
                width={150}
                tick={{ fill: '#94a3b8', fontSize: 11 }}
                tickFormatter={(value) => typeLabel(value)}
              />
              <Tooltip
                contentStyle={tooltipStyle}
                formatter={(value) => [formatNumber(value), 'Achados']}
                labelFormatter={(value) => typeLabel(value)}
              />
              <Bar dataKey="count" radius={[0, 4, 4, 0]} barSize={14}>
                {typeData.map((entry) => (
                  <Cell key={entry.name} fill={TYPE_COLORS[entry.name] || '#64748b'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      <div className="card p-3 sm:p-4">
        <div className="flex flex-col gap-2 lg:flex-row lg:items-center">
          <div className="relative flex-1">
            <Search
              size={16}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
            />
            <input
              type="search"
              className="input pl-9"
              placeholder="Buscar em títulos, justificativas, rotas ou IP mascarado..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              aria-label="Buscar achados"
            />
          </div>
          <div className="grid grid-cols-2 gap-2 sm:flex">
            <select
              className="select sm:w-52"
              value={type}
              onChange={(event) => setType(event.target.value)}
              aria-label="Filtrar por tipo"
            >
              <option value="">Todos os tipos</option>
              {Object.keys(TYPE_COLORS).map((key) => (
                <option key={key} value={key}>
                  {typeLabel(key)}
                </option>
              ))}
            </select>
            <select
              className="select sm:w-44"
              value={severity}
              onChange={(event) => setSeverity(event.target.value)}
              aria-label="Filtrar por severidade"
            >
              <option value="">Todas as severidades</option>
              {SEVERITY_ORDER.map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="btn"
              onClick={() => {
                summary.reload();
                events.reload();
              }}
              disabled={summary.loading || events.loading}
            >
              <RefreshCw
                size={15}
                className={summary.loading || events.loading ? 'animate-spin' : ''}
              />
              <span className="hidden sm:inline">Reavaliar</span>
            </button>
          </div>
        </div>

        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
          <span>
            {formatNumber(events.data?.total || 0)} achado(s) no filtro atual · página {page} de{' '}
            {events.data?.pages || 1}
          </span>
          {Object.entries(data?.by_severity || {}).map(([key, value]) => (
            <span key={key} className="badge border-ink-700 bg-ink-800 text-slate-400">
              {SEVERITY_ORDER.find(([name]) => name === key)?.[1] || key}: {formatNumber(value)}
            </span>
          ))}
        </div>
      </div>

      {events.error && <ErrorBlock message={events.error} onRetry={events.reload} />}

      {!events.error && (
        <div className="space-y-3">
          {events.loading && items.length === 0 && (
            <LoadingBlock label="Carregando achados..." rows={5} />
          )}
          {!events.loading && items.length === 0 && (
            <EmptyBlock
              title="Nenhum achado com esses filtros"
              description="Altere o tipo, a severidade ou o termo de busca para ver outros achados."
            />
          )}
          {items.map((finding) => (
            <FindingCard
              key={finding.id}
              finding={finding}
              open={expanded.has(finding.id)}
              onToggle={() => toggle(finding.id)}
            />
          ))}
        </div>
      )}

      <div className="card overflow-hidden">
        <Pagination
          page={page}
          pages={events.data?.pages || 0}
          total={events.data?.total || 0}
          pageSize={events.data?.page_size || 10}
          onChange={setPage}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <section className="card card-pad">
          <h2 className="text-sm font-semibold text-slate-100">Critérios configuráveis</h2>
          <p className="mt-0.5 text-[11px] text-slate-500">
            Valores aplicados nesta execução. Podem ser alterados por variáveis de ambiente no
            backend ou por query string nos endpoints de auditoria.
          </p>
          <dl className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
            {Object.entries(data?.criteria?.values || {}).map(([key, value]) => (
              <div
                key={key}
                className="flex items-center justify-between gap-2 rounded-lg border border-ink-800 bg-ink-950/40 px-3 py-2"
              >
                <dt className="text-[11px] text-slate-400">{CRITERIA_LABELS[key] || key}</dt>
                <dd className="mono text-[11px] font-semibold text-slate-200">{String(value)}</dd>
              </div>
            ))}
          </dl>
          <div className="mt-3 space-y-1 border-t border-ink-800 pt-3 text-[11px] text-slate-500">
            {Object.entries(data?.criteria?.descriptions || {}).map(([key, text]) => (
              <p key={key}>
                <span className="text-slate-300">{typeLabel(key)}:</span> {text}
              </p>
            ))}
          </div>
          <p className="mt-2 text-[10px] text-slate-600">{data?.criteria?.note}</p>
        </section>

        <section className="card card-pad">
          <h2 className="text-sm font-semibold text-slate-100">Limitações da análise</h2>
          <p className="mt-0.5 text-[11px] text-slate-500">
            Leia antes de tirar conclusões sobre qualquer achado.
          </p>
          <ul className="mt-3 space-y-2">
            {(data?.limitations || []).map((text) => (
              <li key={text} className="flex items-start gap-2 text-[11px] leading-relaxed text-slate-400">
                <Info size={13} className="mt-0.5 shrink-0 text-slate-600" />
                {text}
              </li>
            ))}
          </ul>
          <div className="mt-3 rounded-lg border border-emerald-500/20 bg-emerald-950/10 p-3 text-[11px] leading-relaxed text-emerald-300/80">
            <ShieldCheck size={14} className="mr-1 inline" />
            Os IPs são exibidos mascarados e identificados por uma chave com salt. O endereço
            completo não é exposto na interface.
          </div>
        </section>
      </div>
    </div>
  );
}
