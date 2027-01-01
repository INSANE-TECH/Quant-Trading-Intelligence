/** Sidebar Navigation Component */

import { useState, useEffect } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { cn } from '../../utils/cn';
import {
  LayoutDashboard,
  BarChart2,
  Eye,
  Zap,
  FileText,
  RotateCcw,
  Briefcase,
  Shield,
  Monitor,
  Settings,
  ChevronLeft,
  ChevronRight,
  Home,
  TrendingUp,
  List,
  Target,
  BookOpen,
  RefreshCw,
  Wallet,
  AlertTriangle,
  Terminal,
  Cog
} from 'lucide-react';
import { useSidebarOpen, useSidebarCollapsed, useSidebarActions } from '../../store/appStore';

interface NavItem {
  path: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  collapsedIcon?: React.ComponentType<{ className?: string }>;
  badge?: string | number;
}

const navigation: NavItem[] = [
  { path: '/', label: 'Overview', icon: LayoutDashboard, collapsedIcon: Home },
  { path: '/markets', label: 'Markets', icon: BarChart2, collapsedIcon: TrendingUp },
  { path: '/watchlist', label: 'Watchlist', icon: Eye, collapsedIcon: List },
  { path: '/predictions', label: 'Predictions', icon: Zap, collapsedIcon: Target },
  { path: '/strategies', label: 'Strategies', icon: FileText, collapsedIcon: BookOpen },
  { path: '/backtesting', label: 'Backtesting', icon: RotateCcw, collapsedIcon: RefreshCw },
  { path: '/portfolio', label: 'Portfolio', icon: Briefcase, collapsedIcon: Wallet },
  { path: '/risk', label: 'Risk Management', icon: Shield, collapsedIcon: AlertTriangle },
  { path: '/paper-trading', label: 'Paper Trading', icon: Monitor, collapsedIcon: Terminal },
  { path: '/settings', label: 'Settings', icon: Settings, collapsedIcon: Cog },
];

export function Sidebar() {
  const location = useLocation();
  const sidebarOpen = useSidebarOpen();
  const storeCollapsed = useSidebarCollapsed();
  const { setSidebarOpen, setSidebarCollapsed } = useSidebarActions();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [isMobile, setIsMobile] = useState(false);

  useEffect(() => {
    const checkMobile = () => setIsMobile(window.innerWidth < 1024);
    checkMobile();
    window.addEventListener('resize', checkMobile);
    return () => window.removeEventListener('resize', checkMobile);
  }, []);

  const handleToggle = () => {
    if (isMobile) {
      setMobileOpen(!mobileOpen);
    } else {
      setSidebarCollapsed(!storeCollapsed);
    }
  };

  const handleNavClick = () => {
    if (isMobile) {
      setMobileOpen(false);
      setSidebarOpen(false);
    }
  };

  return (
    <>
      {/* Mobile Overlay */}
      {isMobile && sidebarOpen && (
        <div
          className="sidebar-overlay"
          onClick={() => { setMobileOpen(false); setSidebarOpen(false); }}
          aria-hidden="true"
        />
      )}

      {/* Sidebar */}
      <aside
        className={cn(
          'sidebar',
          storeCollapsed && 'sidebar-collapsed',
          isMobile && (mobileOpen || sidebarOpen ? 'sidebar-open' : 'sidebar-closed')
        )}
        aria-label="Main navigation"
      >
        {/* Logo / Brand */}
        <div className={cn('sidebar-brand', storeCollapsed && 'sidebar-brand-collapsed')}>
          {!storeCollapsed && (
            <NavLink to="/" className="sidebar-brand-link" onClick={handleNavClick}>
              <div className="sidebar-brand-icon">
                <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
                </svg>
              </div>
              <span className="sidebar-brand-text">Quant Trading</span>
            </NavLink>
          )}

          {storeCollapsed && (
            <NavLink to="/" className="sidebar-brand-link sidebar-brand-link-collapsed" onClick={handleNavClick} aria-label="Quant Trading Home">
              <div className="sidebar-brand-icon">
                <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
                </svg>
              </div>
            </NavLink>
          )}

          {!isMobile && (
            <button
              onClick={handleToggle}
              className={cn('sidebar-toggle', storeCollapsed && 'sidebar-toggle-collapsed')}
              aria-label={storeCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              aria-expanded={!storeCollapsed}
            >
              {storeCollapsed ? (
                <ChevronRight className="w-5 h-5" aria-hidden="true" />
              ) : (
                <ChevronLeft className="w-5 h-5" aria-hidden="true" />
              )}
            </button>
          )}
        </div>

        {/* Navigation */}
        <nav className="sidebar-nav" aria-label="Navigation">
          {navigation.map((item) => {
            const isActive = location.pathname === item.path ||
              (item.path !== '/' && location.pathname.startsWith(item.path + '/'));
            const Icon = item.icon;
            const CollapsedIcon = item.collapsedIcon || item.icon;

            return (
              <NavLink
                key={item.path}
                to={item.path}
                onClick={handleNavClick}
                className={cn(
                  'sidebar-nav-item',
                  isActive && 'sidebar-nav-item-active',
                  storeCollapsed && 'sidebar-nav-item-collapsed'
                )}
                aria-current={isActive ? 'page' : undefined}
                title={storeCollapsed ? item.label : undefined}
              >
                <span className={cn('sidebar-nav-icon', storeCollapsed && 'sidebar-nav-icon-collapsed')}>
                  {storeCollapsed ? <CollapsedIcon className="w-5 h-5" aria-hidden="true" /> : <Icon className="w-5 h-5" aria-hidden="true" />}
                </span>
                {!storeCollapsed && (
                  <>
                    <span className="sidebar-nav-label">{item.label}</span>
                    {item.badge && (
                      <span className="sidebar-nav-badge">
                        {item.badge}
                      </span>
                    )}
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Footer / User Section */}
        <div className={cn('sidebar-footer', storeCollapsed && 'sidebar-footer-hidden')}>
          <div className="sidebar-user">
            <div className="sidebar-user-avatar">
              <span className="text-white text-sm font-medium">QT</span>
            </div>
            <div className="sidebar-user-info">
              <p className="sidebar-user-name">Quant Trader</p>
              <p className="sidebar-user-plan">Pro Plan</p>
            </div>
          </div>
        </div>
      </aside>
    </>
  );
}