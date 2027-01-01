import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { QueryProvider } from './api/queryClient';
import { ReactQueryDevtools } from '@tanstack/react-query-devtools';
import { MainLayout } from './layouts/MainLayout';
import { ThemeProvider } from './components/layout/ThemeProvider';
import { Toaster } from './components/ui/Toaster';
import { Overview } from './pages/Overview';
import { Markets } from './pages/Markets';
import { Watchlist } from './pages/Watchlist';
import { Predictions } from './pages/Predictions';
import { Strategies } from './pages/Strategies';
import { Backtesting } from './pages/Backtesting';
import { Portfolio } from './pages/Portfolio';
import { RiskManagement } from './pages/RiskManagement';
import { PaperTrading } from './pages/PaperTrading';
import { Settings } from './pages/Settings';

function App() {
  return (
    <QueryProvider>
      <BrowserRouter>
        <ThemeProvider>
          <MainLayout>
            <Routes>
              <Route path="/" element={<Overview />} />
              <Route path="/markets" element={<Markets />} />
              <Route path="/watchlist" element={<Watchlist />} />
              <Route path="/predictions" element={<Predictions />} />
              <Route path="/strategies" element={<Strategies />} />
              <Route path="/backtesting" element={<Backtesting />} />
              <Route path="/portfolio" element={<Portfolio />} />
              <Route path="/risk-management" element={<RiskManagement />} />
              <Route path="/paper-trading" element={<PaperTrading />} />
              <Route path="/settings" element={<Settings />} />
            </Routes>
          </MainLayout>
          <Toaster />
        </ThemeProvider>
        <ReactQueryDevtools initialIsOpen={false} />
      </BrowserRouter>
    </QueryProvider>
  );
}

export default App;