/** App Shell Layout Component */

import { Outlet } from 'react-router-dom';
import { Sidebar } from './Sidebar';
import { TopNav } from './TopNav';
import { useAppStore } from '../../store/appStore';
import { ModalRenderer } from '../modals/ModalRenderer';

interface AppShellProps {
  children?: React.ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  const sidebarOpen = useAppStore((state) => state.sidebarOpen);

  return (
    <div className="flex min-h-screen bg-base text-text-primary antialiased overflow-hidden">
      {/* Sidebar */}
      <Sidebar />

      {/* Main Content */}
      <div className="flex flex-col flex-1 min-w-0 transition-all duration-300 ease-in-out">
        {/* Top Navigation */}
        <TopNav />

        {/* Page Content */}
        <main
          className="flex-1 overflow-y-auto p-4 lg:p-6"
          role="main"
          id="main-content"
        >
          {children || <Outlet />}
        </main>
      </div>

      {/* Mobile sidebar toggle button */}
      <button
        className={`fixed bottom-4 right-4 z-40 lg:hidden p-3 rounded-full bg-card border border-border-primary shadow-lg
          hover:bg-card-hover transition-colors focus:outline-none focus:ring-2 focus:ring-brand
          ${sidebarOpen ? 'hidden' : ''}`}
        onClick={() => useAppStore.getState().setSidebarOpen(true)}
        aria-label="Open navigation menu"
      >
        <svg className="w-6 h-6 text-text-primary" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
        </svg>
      </button>

      {/* Global Modal Renderer */}
      <ModalRenderer />
    </div>
  );
}

// Empty shell for pages that don't need the full layout (e.g., login)
export function EmptyShell({ children }: AppShellProps) {
  return (
    <div className="min-h-screen bg-base text-text-primary antialiased flex items-center justify-center p-4">
      {children}
    </div>
  );
}