export const LEVEL_LABELS = {
  INFO: 'INFO',
  WARN: 'WARN',
  ERROR: 'ERROR',
};

export const TYPE_LABELS = {
  coordinated_activity: 'Campanha coordenada',
  credential_abuse: 'Abuso de credenciais',
  blocked_scan: 'Varredura bloqueada',
  rate_limit_abuse: 'Limite de taxa',
  request_burst: 'Pico de requisições',
  payment_failure_peak: 'Pico de pagamento',
  service_error_peak: 'Pico de erros 5xx',
  stock_order_failure: 'Falha de estoque',
  order_integrity: 'Integridade de pedido',
};

export const SEVERITY_LABELS = {
  high: 'Alta',
  medium: 'Média',
  low: 'Baixa',
  info: 'Informativa',
};

const numberFormatter = new Intl.NumberFormat('pt-BR');

export function formatNumber(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  return numberFormatter.format(Number(value));
}

export function formatCompact(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return '—';
  if (Math.abs(number) >= 1_000_000) return `${(number / 1_000_000).toFixed(1)}M`;
  if (Math.abs(number) >= 1_000) return `${(number / 1_000).toFixed(1)}k`;
  return formatNumber(number);
}

export function formatPercent(value, digits = 2) {
  const number = Number(value);
  if (!Number.isFinite(number)) return '—';
  return `${number.toLocaleString('pt-BR', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}%`;
}

export function formatDuration(ms) {
  const number = Number(ms);
  if (!Number.isFinite(number)) return '—';
  if (number >= 1000) {
    return `${(number / 1000).toLocaleString('pt-BR', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })} s`;
  }
  return `${number.toLocaleString('pt-BR', {
    minimumFractionDigits: number % 1 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  })} ms`;
}

export function formatDateTime(iso) {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat('pt-BR', {
    timeZone: 'UTC',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).format(date);
}

export function formatShortDateTime(iso) {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat('pt-BR', {
    timeZone: 'UTC',
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).format(date);
}

export function formatBucket(bucket, interval = 'hour') {
  if (!bucket) return '';
  const [datePart, timePart = ''] = bucket.split('T');
  const [, month, day] = datePart.split('-');
  if (interval === 'minute') {
    return `${day}/${month} ${timePart.slice(0, 5)}`;
  }
  return `${day}/${month} ${timePart.slice(0, 2)}h`;
}

export function formatBytes(bytes) {
  const number = Number(bytes);
  if (!Number.isFinite(number)) return '—';
  if (number >= 1024 ** 3) return `${(number / 1024 ** 3).toFixed(2)} GB`;
  if (number >= 1024 ** 2) return `${(number / 1024 ** 2).toFixed(1)} MB`;
  if (number >= 1024) return `${(number / 1024).toFixed(1)} KB`;
  return `${formatNumber(number)} B`;
}

export function formatEta(seconds) {
  const number = Number(seconds);
  if (!Number.isFinite(number) || number <= 0) return '—';
  if (number < 60) return `${Math.round(number)} s`;
  const minutes = Math.floor(number / 60);
  const rest = Math.round(number % 60);
  return `${minutes} min ${rest}s`;
}

export function statusTone(status) {
  const code = Number(status);
  if (code >= 500) return 'text-rose-400';
  if (code >= 400) return 'text-amber-400';
  if (code >= 300) return 'text-sky-400';
  return 'text-emerald-400';
}

export function levelBadgeClass(level) {
  if (level === 'ERROR') return 'badge badge-error';
  if (level === 'WARN') return 'badge badge-warn';
  return 'badge badge-info';
}

export function severityBadgeClass(severity) {
  if (severity === 'high') return 'badge badge-high';
  if (severity === 'medium') return 'badge badge-medium';
  return 'badge badge-low';
}

export function typeLabel(type) {
  return TYPE_LABELS[type] || type;
}

/** Converte um datetime-local (UTC) para ISO com Z. */
export function localInputToIso(value) {
  if (!value) return '';
  return `${value.length === 16 ? `${value}:00` : value}Z`;
}

/** Converte ISO em valor aceito por input datetime-local. */
export function isoToLocalInput(iso) {
  if (!iso) return '';
  return iso.slice(0, 16);
}

export function subtractHours(iso, hours) {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return new Date(date.getTime() - hours * 3600 * 1000).toISOString();
}
