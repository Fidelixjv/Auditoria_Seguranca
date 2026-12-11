export default function ChartCard({ title, subtitle, actions, children, height = 280 }) {
  return (
    <section className="card card-pad">
      <div className="mb-4 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold text-slate-100">{title}</h2>
          {subtitle && <p className="mt-0.5 text-[11px] text-slate-500">{subtitle}</p>}
        </div>
        {actions}
      </div>
      <div style={{ height }} className="w-full">
        {children}
      </div>
    </section>
  );
}
