export default function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = 'neutral',
  loading = false,
}) {
  const toneClasses = {
    neutral: 'text-slate-100',
    info: 'text-sky-300',
    warn: 'text-amber-300',
    error: 'text-rose-300',
    success: 'text-emerald-300',
    accent: 'text-accent-400',
  };

  const iconClasses = {
    neutral: 'bg-ink-800 text-slate-400 ring-ink-700',
    info: 'bg-sky-500/10 text-sky-300 ring-sky-500/20',
    warn: 'bg-amber-500/10 text-amber-300 ring-amber-500/20',
    error: 'bg-rose-500/10 text-rose-300 ring-rose-500/20',
    success: 'bg-emerald-500/10 text-emerald-300 ring-emerald-500/20',
    accent: 'bg-accent-500/10 text-accent-400 ring-accent-500/20',
  };

  return (
    <div className="card card-pad" title={hint}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            {label}
          </p>
          {loading ? (
            <div className="skeleton mt-2 h-7 w-24" />
          ) : (
            <p className={`mt-1.5 truncate text-2xl font-semibold tracking-tight ${toneClasses[tone]}`}>
              {value}
            </p>
          )}
          {hint && <p className="mt-1 truncate text-[11px] text-slate-500">{hint}</p>}
        </div>
        {Icon && (
          <span
            className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg ring-1 ${iconClasses[tone]}`}
          >
            <Icon size={17} />
          </span>
        )}
      </div>
    </div>
  );
}
