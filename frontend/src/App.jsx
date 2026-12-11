import { useState } from 'react';
import { Route, Routes, useLocation } from 'react-router-dom';
import Sidebar from './components/Sidebar.jsx';
import Header from './components/Header.jsx';
import Dashboard from './pages/Dashboard.jsx';
import Logs from './pages/Logs.jsx';
import Audit from './pages/Audit.jsx';
import { EmptyBlock } from './components/States.jsx';

const PAGES = {
  '/': {
    title: 'Visão geral',
    subtitle: 'Métricas consolidadas dos registros reais importados',
  },
  '/logs': {
    title: 'Logs',
    subtitle: 'Exploração paginada com busca, filtros e detalhe do registro',
  },
  '/audit': {
    title: 'Auditoria',
    subtitle: 'Eventos suspeitos que merecem investigação humana',
  },
};

export default function App() {
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();
  const page = PAGES[location.pathname] || {
    title: 'Observa',
    subtitle: 'Dashboard de logs e auditoria',
  };

  return (
    <div className="min-h-screen bg-ink-950">
      <Sidebar open={menuOpen} onClose={() => setMenuOpen(false)} />
      <div className="lg:pl-64">
        <Header title={page.title} subtitle={page.subtitle} onMenu={() => setMenuOpen(true)} />
        <main className="mx-auto w-full max-w-[1600px] px-3 py-4 sm:px-6 lg:px-8">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/logs" element={<Logs />} />
            <Route path="/audit" element={<Audit />} />
            <Route
              path="*"
              element={
                <EmptyBlock
                  title="Página não encontrada"
                  description="Use o menu lateral para voltar à visão geral, aos logs ou à auditoria."
                />
              }
            />
          </Routes>
        </main>
      </div>
    </div>
  );
}
