import { useMemo, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Database,
  Info,
  RefreshCw,
  Server,
  ShieldX,
  Timer,
  XCircle,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  ComposedChart,
} from 'recharts';
import { api } from '../services/api.js';
import { useApi } from '../hooks/useApi.js';
import {
  formatBucket,
  formatCompact,
  formatDateTime,
  formatDuration,
  formatNumber,
  formatPercent,
  subtractHours,
} from '../utils/format.js';
import StatCard from '../components/StatCard.jsx';
import ChartCard from '../components/ChartCard.jsx';
import { EmptyBlock, ErrorBlock, LoadingBlock } from '../components/States.jsx';

const LEVEL_COLORS = {
  INFO: '#38bdf8',
  WARN: '#fbbf24',
  ERROR: '#fb7185',
};

const SERVICE_COLORS = [
  '#38bdf8',
  '#22d3ee',
  '#a78bfa',
  '#f472b6',
  '#fbbf24',
  '#34d399',
  '#f87171',
];

const PERIODS = [
  { id: 'all', label: 'Tudo', hours: null },
  { id: '6h', label: '6h', hours: 6 },
  { id: '24h', label: '24h', hours: 24 },
  { id: '7d', label: '7d', hours: 168 },
];

const tooltipStyle = {
  backgroundColor: '#0d1628',
  border: '1px solid #24395a',
  borderRadius: '10px',
  fontSize: '12px',
  color: '#e2e8f0',
  boxShadow: '0 12px 32px -12px rgba(0,0,0,0.8)',
};

function axisProps() {
  return {
    tick: { fill: '#64748b', fontSize: 11 },
    tickLine: false,
    axisLine: false,
  };
}

export default function Dashboard() {
  const [period, setPeriod] = useState('all');
  const [service, setService] = useState('');

  const filters = useApi((signal) => api.dashboardFilters(signal), []);
  const periodEnd = filters.data?.period_end || null;

  const from = useMemo(() => {
    const selected = PERIODS.find((item) => item.id === period);
    if (!selected?.hours || !periodEnd) return '';
    return subtractHours(periodEnd, selected.hours);
  }, [period, periodEnd]);

  const interval = period === '6h' ? 'minute' : 'hour';
  const params = { from, service: service || null };

  const summary = useApi(
    (signal) => api.summary(params, signal),
    [from, service],
  );
  const charts = useApi(
    (signal) => api.charts({ ...params, interval }, signal),
    [from, service, interval],
  );

  const refresh = () => {
    filters.reload();
    summary.reload();
    charts.reload();
  };

  const data = summary.data;
  const chartData = charts.data;
  const loadingSummary = summary.loading && !data;
  const loadingCharts = charts.loading && !chartData;

  const levelData = chartData?.levels || [];
  const errorSeries = (chartData?.time_series || []).map((point) => ({
    ...point,
    client_errors: Math.max(0, point.http_errors - point.server_errors),
  }));
  const topStatuses = (chartData?.status_codes || []).slice(0, 10);
  const services = chartData?.services || [];

  if (filters.error) {
    return (
      <ErrorBlock
        message={`${filters.error}. Verifique se o backend está em execução e se os dados foram importados.`}
        onRetry={filters.reload}
      />
    );
  }

  if (!filters.loading && filters.data && filters.data.total_records === 0) {
    return (
      <EmptyBlock
        title="Nenhum registro importado"
        description="Use o botão de importação no topo da página para processar o arquivo JSONL.gz. A interface será preenchida com os dados reais."
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="card flex flex-col gap-3 p-3 sm:p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Período
            </span>
            {PERIODS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setPeriod(item.id)}
                className={`rounded-md border px-2.5 py-1 text-xs font-medium transition ${
                  period === item.id
                    ? 'border-accent-500/60 bg-accent-500/15 text-accent-300'
                    : 'border-ink-700 text-slate-400 hover:border-ink-600 hover:text-slate-200'
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              className="select w-auto min-w-[170px]"
              value={service}
              onChange={(event) => setService(event.target.value)}
              aria-label="Filtrar por serviço"
            >
              <option value="">Todos os serviços</option>
              {(filters.data?.services || []).map((item) => (
                <option key={item.value} value={item.value}>
                  {item.value}
                </option>
              ))}
            </select>
            <button
              type="button"
              className="btn px-2.5 py-1.5"
              onClick={refresh}
              disabled={summary.loading || charts.loading}
            >
              <RefreshCw
                size={14}
                className={summary.loading || charts.loading ? 'animate-spin' : ''}
              />
              Atualizar
            </button>
          </div>
        </div>

        <p className="text-[11px] text-slate-500">
          Janela exibida:{' '}
          <span className="text-slate-300">
            {formatDateTime(chartData?.period_start || filters.data?.period_start)} →{' '}
            {formatDateTime(chartData?.period_end || filters.data?.period_end)}
          </span>{' '}
          (UTC)
          {service && (
            <>
              {' '}
              · serviço <span className="text-slate-300">{service}</span>
            </>
          )}
        </p>
      </div>

      {summary.error && <ErrorBlock message={summary.error} onRetry={summary.reload} />}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total de registros"
          value={formatNumber(data?.total_records)}
          hint="Eventos importados do arquivo"
          icon={Database}
          tone="accent"
          loading={loadingSummary}
        />
        <StatCard
          label="INFO"
          value={formatNumber(data?.info_count)}
          hint="Nível informativo (2xx)"
          icon={Info}
          tone="info"
          loading={loadingSummary}
        />
        <StatCard
          label="WARN"
          value={formatNumber(data?.warn_count)}
          hint="Nível de alerta (4xx)"
          icon={AlertTriangle}
          tone="warn"
          loading={loadingSummary}
        />
        <StatCard
          label="ERROR"
          value={formatNumber(data?.error_count)}
          hint="Nível de erro (5xx)"
          icon={XCircle}
          tone="error"
          loading={loadingSummary}
        />
        <StatCard
          label="Requisições"
          value={formatNumber(data?.total_requests)}
          hint="Requisições registradas no período"
          icon={Activity}
          tone="neutral"
          loading={loadingSummary}
        />
        <StatCard
          label="Erros HTTP (≥400)"
          value={formatNumber(data?.http_errors)}
          hint={`Taxa de erro: ${formatPercent(data?.error_rate)}`}
          icon={ShieldX}
          tone="error"
          loading={loadingSummary}
        />
        <StatCard
          label="Tempo médio de resposta"
          value={formatDuration(data?.avg_duration_ms)}
          hint={`p95: ${data?.p95_duration_ms != null ? formatDuration(data.p95_duration_ms) : '—'}`}
          icon={Timer}
          tone="success"
          loading={loadingSummary}
        />
        <StatCard
          label="Serviços monitorados"
          value={formatNumber(data?.services_count)}
          hint={`${formatNumber(data?.hosts_count)} hosts distintos`}
          icon={Server}
          tone="accent"
          loading={loadingSummary}
        />
      </div>

      {charts.error && <ErrorBlock message={charts.error} onRetry={charts.reload} />}

      {loadingCharts ? (
        <LoadingBlock label="Calculando gráficos a partir dos agregados..." rows={6} />
      ) : (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <ChartCard
            title="Distribuição por nível"
            subtitle="O nível é derivado da classe HTTP do registro"
            height={270}
            actions={
              <span className="badge border-ink-700 bg-ink-800 text-slate-400">
                {formatNumber(data?.total_records)} eventos
              </span>
            }
          >
            <div className="flex h-full flex-col items-center gap-3 sm:flex-row">
              <div className="h-44 w-full sm:w-1/2">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={levelData}
                      dataKey="count"
                      nameKey="level"
                      innerRadius="55%"
                      outerRadius="85%"
                      paddingAngle={2}
                      stroke="none"
                    >
                      {levelData.map((entry) => (
                        <Cell
                          key={entry.level}
                          fill={LEVEL_COLORS[entry.level] || '#64748b'}
                        />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={tooltipStyle}
                      formatter={(value, _name, item) => [
                        `${formatNumber(value)} (${formatPercent(item?.payload?.percentage)})`,
                        item?.payload?.level,
                      ]}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <ul className="w-full space-y-2 sm:w-1/2">
                {levelData.map((item) => (
                  <li
                    key={item.level}
                    className="flex items-center justify-between gap-2 rounded-lg border border-ink-800 bg-ink-950/40 px-3 py-2"
                  >
                    <span className="flex items-center gap-2 text-xs text-slate-300">
                      <span
                        className="h-2.5 w-2.5 rounded-sm"
                        style={{ background: LEVEL_COLORS[item.level] || '#64748b' }}
                      />
                      {item.level}
                    </span>
                    <span className="text-xs text-slate-400">
                      {formatNumber(item.count)} · {formatPercent(item.percentage)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </ChartCard>

          <ChartCard
            title="Volume de requisições"
            subtitle={`Agregação por ${interval === 'minute' ? 'minuto' : 'hora'} (UTC)`}
          >
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData?.time_series || []}>
                <defs>
                  <linearGradient id="volumeFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#38bdf8" stopOpacity={0.45} />
                    <stop offset="100%" stopColor="#38bdf8" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#1a2a45" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="bucket"
                  {...axisProps()}
                  tickFormatter={(value) => formatBucket(value, interval)}
                  minTickGap={24}
                />
                <YAxis {...axisProps()} width={48} tickFormatter={formatCompact} />
                <Tooltip
                  contentStyle={tooltipStyle}
                  labelFormatter={(value) => `${formatBucket(value, interval)} UTC`}
                  formatter={(value) => [formatNumber(value), 'Requisições']}
                />
                <Area
                  type="monotone"
                  dataKey="total"
                  stroke="#38bdf8"
                  strokeWidth={2}
                  fill="url(#volumeFill)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </ChartCard>

          <ChartCard
            title="Erros ao longo do tempo"
            subtitle="4xx (WARN) e 5xx (ERROR) por período"
          >
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={errorSeries}>
                <CartesianGrid stroke="#1a2a45" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="bucket"
                  {...axisProps()}
                  tickFormatter={(value) => formatBucket(value, interval)}
                  minTickGap={24}
                />
                <YAxis {...axisProps()} width={48} tickFormatter={formatCompact} />
                <Tooltip
                  contentStyle={tooltipStyle}
                  labelFormatter={(value) => `${formatBucket(value, interval)} UTC`}
                  formatter={(value, name) => [
                    formatNumber(value),
                    name === 'client_errors' ? '4xx' : '5xx',
                  ]}
                />
                <Legend
                  wrapperStyle={{ fontSize: 12, color: '#94a3b8' }}
                  formatter={(value) => (value === 'client_errors' ? '4xx' : '5xx')}
                />
                <Area
                  type="monotone"
                  dataKey="client_errors"
                  stackId="errors"
                  stroke="#fbbf24"
                  fill="#fbbf24"
                  fillOpacity={0.28}
                />
                <Area
                  type="monotone"
                  dataKey="server_errors"
                  stackId="errors"
                  stroke="#fb7185"
                  fill="#fb7185"
                  fillOpacity={0.35}
                />
              </AreaChart>
            </ResponsiveContainer>
          </ChartCard>

          <ChartCard
            title="Logs por serviço"
            subtitle="Volume total e taxa de erro por serviço"
          >
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={services} layout="vertical" margin={{ left: 8, right: 16 }}>
                <CartesianGrid stroke="#1a2a45" strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" {...axisProps()} tickFormatter={formatCompact} />
                <YAxis
                  type="category"
                  dataKey="service"
                  {...axisProps()}
                  width={118}
                  tick={{ fill: '#94a3b8', fontSize: 11 }}
                />
                <Tooltip
                  contentStyle={tooltipStyle}
                  formatter={(value, _name, item) => [
                    `${formatNumber(value)} · ${formatPercent(item?.payload?.error_rate)} de erro`,
                    'Registros',
                  ]}
                />
                <Bar dataKey="count" radius={[0, 4, 4, 0]} barSize={16}>
                  {services.map((entry, index) => (
                    <Cell
                      key={entry.service}
                      fill={SERVICE_COLORS[index % SERVICE_COLORS.length]}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </ChartCard>

          <ChartCard
            title="Códigos HTTP"
            subtitle="Top 10 códigos por volume no período"
          >
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={topStatuses}>
                <CartesianGrid stroke="#1a2a45" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="status" {...axisProps()} />
                <YAxis {...axisProps()} width={52} tickFormatter={formatCompact} />
                <Tooltip
                  contentStyle={tooltipStyle}
                  formatter={(value) => [formatNumber(value), 'Respostas']}
                  labelFormatter={(value) => `HTTP ${value}`}
                />
                <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                  {topStatuses.map((entry) => (
                    <Cell
                      key={entry.status}
                      fill={
                        entry.status >= 500
                          ? '#fb7185'
                          : entry.status >= 400
                            ? '#fbbf24'
                            : entry.status >= 300
                              ? '#38bdf8'
                              : '#34d399'
                      }
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </ChartCard>

          <ChartCard
            title="Tempo de resposta por serviço"
            subtitle="Média e p95 (histograma horário de durações)"
          >
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={services} margin={{ left: 4, right: 8 }}>
                <CartesianGrid stroke="#1a2a45" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="service"
                  {...axisProps()}
                  tick={{ fill: '#94a3b8', fontSize: 10 }}
                  interval={0}
                  angle={-18}
                  textAnchor="end"
                  height={54}
                />
                <YAxis {...axisProps()} width={56} tickFormatter={(value) => `${value}ms`} />
                <Tooltip
                  contentStyle={tooltipStyle}
                  formatter={(value, name) => [
                    formatDuration(value),
                    name === 'avg_duration_ms' ? 'Média' : 'p95',
                  ]}
                />
                <Legend
                  wrapperStyle={{ fontSize: 12 }}
                  formatter={(value) => (value === 'avg_duration_ms' ? 'Média' : 'p95')}
                />
                <Bar dataKey="avg_duration_ms" fill="#38bdf8" radius={[4, 4, 0, 0]} barSize={16} />
                <Line
                  type="monotone"
                  dataKey="p95_duration_ms"
                  stroke="#a78bfa"
                  strokeWidth={2}
                  dot={{ r: 2.5 }}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </ChartCard>
        </div>
      )}

      <p className="px-1 text-[11px] leading-relaxed text-slate-600">
        Os níveis INFO/WARN/ERROR correspondem exatamente às classes HTTP 2xx/4xx/5xx neste
        dataset. Os percentuais de erro são calculados sobre o total de registros do período
        selecionado. Nenhum valor é simulado na interface.
      </p>
    </div>
  );
}
