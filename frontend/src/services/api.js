const API_BASE = import.meta.env.VITE_API_URL || '';

function buildQuery(params = {}) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value === null || value === undefined) return;
    const text = String(value).trim();
    if (text === '') return;
    search.set(key, text);
  });
  const query = search.toString();
  return query ? `?${query}` : '';
}

async function request(path, { params, signal, method = 'GET', body } = {}) {
  const response = await fetch(`${API_BASE}${path}${buildQuery(params)}`, {
    method,
    signal,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });

  if (!response.ok) {
    let detail = `Falha na requisição (${response.status})`;
    try {
      const payload = await response.json();
      if (payload?.detail) {
        detail =
          typeof payload.detail === 'string'
            ? payload.detail
            : JSON.stringify(payload.detail);
      }
    } catch {
      // mantém a mensagem padrão
    }
    throw new Error(detail);
  }

  return response.json();
}

export const api = {
  health: (signal) => request('/api/health', { signal }),
  summary: (params, signal) => request('/api/dashboard/summary', { params, signal }),
  charts: (params, signal) => request('/api/dashboard/charts', { params, signal }),
  dashboardFilters: (signal) => request('/api/dashboard/filters', { signal }),
  logs: (params, signal) => request('/api/logs', { params, signal }),
  logDetail: (id, signal) => request(`/api/logs/${id}`, { signal }),
  logsMeta: (signal) => request('/api/logs/meta', { signal }),
  auditSummary: (params, signal) => request('/api/audit/summary', { params, signal }),
  auditEvents: (params, signal) => request('/api/audit/events', { params, signal }),
  auditRules: (signal) => request('/api/audit/rules', { signal }),
  importStatus: (signal) => request('/api/import/status', { signal }),
  startImport: (body) => request('/api/import/start', { method: 'POST', body }),
};

export { API_BASE };
