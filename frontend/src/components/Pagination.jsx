import { ChevronLeft, ChevronRight } from 'lucide-react';
import { formatNumber } from '../utils/format.js';

export default function Pagination({ page, pages, total, pageSize, onChange }) {
  const safePages = Math.max(pages || 0, 1);
  return (
    <div className="flex flex-col items-center justify-between gap-3 border-t border-ink-800 px-4 py-3 text-xs text-slate-500 sm:flex-row">
      <p>
        {formatNumber(total)} registro(s)
        {total > 0 && ` · página ${page} de ${formatNumber(safePages)}`}
        {total > 0 && ` · ${formatNumber(pageSize)} por página`}
      </p>
      <div className="flex items-center gap-2">
        <button
          type="button"
          className="btn px-2.5 py-1.5"
          onClick={() => onChange(page - 1)}
          disabled={page <= 1}
          aria-label="Página anterior"
        >
          <ChevronLeft size={15} />
          Anterior
        </button>
        <button
          type="button"
          className="btn px-2.5 py-1.5"
          onClick={() => onChange(page + 1)}
          disabled={page >= safePages}
          aria-label="Próxima página"
        >
          Próxima
          <ChevronRight size={15} />
        </button>
      </div>
    </div>
  );
}
