/** Top Navigation Bar Component */

import { useState, useRef, useEffect } from 'react';
import { cn } from '../../utils/cn';
import {
  Bell,
  Moon,
  Sun,
  Monitor,
  LogOut,
  Settings,
  ChevronDown,
  RotateCcw,
  Search,
  Plus
} from 'lucide-react';
import {
  useSelectedAccount,
  useTheme,
  useNotifications,
  useConnectionStatus,
  useGlobalLoading,
  useThemeActions,
  useAccountActions,
  useNotificationActions,
  useModalActions
} from '../../store/appStore';
import { useAccounts } from '../../api/hooks';
import { Button } from '../ui/Button';
import { Input } from '../ui/Input';

export function TopNav() {
  const selectedAccount = useSelectedAccount();
  const theme = useTheme();
  const { setTheme } = useThemeActions();
  const connectionStatus = useConnectionStatus();
  const globalLoading = useGlobalLoading();
  const notifications = useNotifications();
  const { setSelectedAccount } = useAccountActions();
  const { removeNotification, clearNotifications, markNotificationRead } = useNotificationActions();
  const { openModal } = useModalActions();
  const { data: accounts = [] } = useAccounts(true);

  const [showAccountDropdown, setShowAccountDropdown] = useState(false);
  const [showNotifications, setShowNotifications] = useState(false);
  const [showUserMenu, setShowUserMenu] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');

  const accountDropdownRef = useRef<HTMLDivElement>(null);
  const notificationsRef = useRef<HTMLDivElement>(null);
  const userMenuRef = useRef<HTMLDivElement>(null);

  // Click outside handlers
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (accountDropdownRef.current && !accountDropdownRef.current.contains(event.target as Node)) {
        setShowAccountDropdown(false);
      }
      if (notificationsRef.current && !notificationsRef.current.contains(event.target as Node)) {
        setShowNotifications(false);
      }
      if (userMenuRef.current && !userMenuRef.current.contains(event.target as Node)) {
        setShowUserMenu(false);
      }
    }

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Keyboard shortcut for Escape to close dropdowns
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setShowAccountDropdown(false);
        setShowNotifications(false);
        setShowUserMenu(false);
      }
    }

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, []);

  const unreadCount = notifications.filter(n => !n.read).length;

  const toggleTheme = () => {
    const themes: Array<'dark' | 'light' | 'system'> = ['dark', 'light', 'system'];
    const currentIndex = themes.indexOf(theme);
    const nextIndex = (currentIndex + 1) % themes.length;
    setTheme(themes[nextIndex]);
  };

  const themeIcons = {
    dark: Moon,
    light: Sun,
    system: Monitor,
  };

  const ThemeIcon = themeIcons[theme];

  return (
    <header className="topnav">
      {/* Left: Command Palette / Search */}
      <div className="topnav-search">
        <div className="topnav-search-inner">
          <Search className="topnav-search-icon" aria-hidden="true" />
          <Input
            type="search"
            placeholder="Search symbols, commands... (⌘K)"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="topnav-search-input"
            aria-label="Search"
          />
        </div>
      </div>

      {/* Center: Connection Status & Account Selector */}
      <div className="topnav-center">
        {/* Connection Status */}
        <div className="topnav-connection">
          <span className={cn(
            'topnav-connection-dot',
            connectionStatus === 'connected' && 'topnav-connection-connected',
            connectionStatus === 'disconnected' && 'topnav-connection-disconnected',
            connectionStatus === 'checking' && 'topnav-connection-checking'
          )} aria-hidden="true" />
          <span className="topnav-connection-text">{connectionStatus}</span>
        </div>

        {/* Account Selector */}
        <div className="topnav-account" ref={accountDropdownRef}>
          <button
            onClick={() => setShowAccountDropdown(!showAccountDropdown)}
            className={cn(
              'topnav-account-trigger',
              showAccountDropdown && 'topnav-account-trigger-open'
            )}
            aria-expanded={showAccountDropdown}
            aria-haspopup="listbox"
            aria-label="Select account"
          >
            <div className="topnav-account-icon">
              <svg className="w-5 h-5 text-brand" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <div className="topnav-account-info">
              <p className="topnav-account-label">Account</p>
              <p className="topnav-account-name">
                {selectedAccount?.name || selectedAccount?.id?.slice(0, 8) || 'Select Account'}
              </p>
            </div>
            <ChevronDown className={cn('topnav-account-chevron', showAccountDropdown && 'topnav-account-chevron-open')} aria-hidden="true" />
          </button>

          {showAccountDropdown && (
            <div className="dropdown topnav-account-dropdown">
              {accounts.length === 0 ? (
                <div className="dropdown-section topnav-account-empty">
                  <p className="text-text-muted text-sm mb-2">No accounts found</p>
                  <Button size="sm" variant="primary" onClick={() => openModal('create-account')}>
                    <Plus className="w-4 h-4 mr-1" aria-hidden="true" />
                    Create Account
                  </Button>
                </div>
              ) : (
                <>
                  {accounts.map((account) => (
                    <button
                      key={account.id}
                      onClick={() => {
                        setSelectedAccount(account);
                        setShowAccountDropdown(false);
                      }}
                      className={cn(
                        'dropdown-item topnav-account-option',
                        selectedAccount?.id === account.id && 'topnav-account-option-selected'
                      )}
                      role="option"
                      aria-selected={selectedAccount?.id === account.id}
                    >
                      <div className={cn(
                        'w-2 h-2 rounded-full',
                        account.is_active ? 'bg-profit' : 'bg-text-muted'
                      )} aria-hidden="true" />
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-text-primary truncate">{account.name}</p>
                        <p className="text-xs text-text-muted truncate">{account.id.slice(0, 8)}...</p>
                      </div>
                      {selectedAccount?.id === account.id && (
                        <svg className="w-4 h-4 text-brand flex-shrink-0" fill="currentColor" viewBox="0 0 20 20" aria-hidden="true">
                          <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                        </svg>
                      )}
                    </button>
                  ))}
                  <hr className="dropdown-divider" />
                  <button
                    onClick={() => {
                      openModal('create-account');
                      setShowAccountDropdown(false);
                    }}
                    className="dropdown-item topnav-account-create"
                  >
                    <Plus className="w-4 h-4 flex-shrink-0" aria-hidden="true" />
                    <span className="text-sm font-medium">Create New Account</span>
                  </button>
                </>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Right: Notifications, Theme, User Menu */}
      <div className="topnav-right">
        {/* Notifications */}
        <div className="topnav-notifications" ref={notificationsRef}>
          <button
            onClick={() => setShowNotifications(!showNotifications)}
            className={cn(
              'topnav-icon-btn',
              showNotifications && 'topnav-icon-btn-open'
            )}
            aria-expanded={showNotifications}
            aria-haspopup="listbox"
            aria-label={`Notifications${unreadCount > 0 ? `, ${unreadCount} unread` : ''}`}
          >
            <Bell className="w-5 h-5" aria-hidden="true" />
            {unreadCount > 0 && (
              <span className="topnav-badge">
                {unreadCount > 9 ? '9+' : unreadCount}
              </span>
            )}
          </button>

          {showNotifications && (
            <div className="dropdown topnav-notifications-dropdown">
              <div className="dropdown-header topnav-notifications-header">
                <h3 className="text-label font-semibold text-text-primary">Notifications</h3>
                <div className="flex items-center gap-2">
                  {notifications.length > 0 && (
                    <Button variant="ghost" size="sm" onClick={clearNotifications}>
                      Clear all
                    </Button>
                  )}
                </div>
              </div>

              <div className="dropdown-body topnav-notifications-body">
                {notifications.length === 0 ? (
                  <div className="topnav-notifications-empty">
                    <Bell className="w-8 h-8 mx-auto mb-2 opacity-50" aria-hidden="true" />
                    <p className="text-text-muted">No notifications</p>
                  </div>
                ) : (
                  <ul role="listbox" aria-label="Notifications">
                    {notifications.map((notification) => (
                      <li key={notification.id} role="option">
                        <button
                          onClick={() => {
                            if (!notification.read) {
                              markNotificationRead(notification.id);
                            }
                            removeNotification(notification.id);
                          }}
                          className={cn(
                            'dropdown-item topnav-notification-item',
                            !notification.read && 'topnav-notification-unread'
                          )}
                        >
                          <div className={cn(
                            'w-2 h-2 mt-2 flex-shrink-0 rounded-full',
                            notification.type === 'success' && 'bg-profit',
                            notification.type === 'error' && 'bg-loss',
                            notification.type === 'warning' && 'bg-warning',
                            notification.type === 'info' && 'bg-info',
                          )} aria-hidden="true" />
                          <div className="flex-1 min-w-0">
                            <p className="text-sm font-medium text-text-primary">{notification.title}</p>
                            {notification.message && (
                              <p className="text-xs text-text-muted mt-0.5">{notification.message}</p>
                            )}
                          </div>
                          <button
                            onClick={(e) => { e.stopPropagation(); removeNotification(notification.id); }}
                            className="topnav-notification-dismiss"
                            aria-label="Dismiss"
                          >
                            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                            </svg>
                          </button>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Theme Toggle */}
        <button
          onClick={toggleTheme}
          className="topnav-icon-btn"
          aria-label={`Current theme: ${theme}. Click to cycle.`}
        >
          <ThemeIcon className="w-5 h-5" aria-hidden="true" />
        </button>

        {/* User Menu */}
        <div className="topnav-user" ref={userMenuRef}>
          <button
            onClick={() => setShowUserMenu(!showUserMenu)}
            className={cn(
              'topnav-user-trigger',
              showUserMenu && 'topnav-user-trigger-open'
            )}
            aria-expanded={showUserMenu}
            aria-haspopup="menu"
            aria-label="User menu"
          >
            <div className="topnav-user-avatar">
              <span className="text-white text-sm font-medium">QT</span>
            </div>
            <span className="topnav-user-name">Quant Trader</span>
            <ChevronDown className="w-4 h-4 text-text-muted" aria-hidden="true" />
          </button>

          {showUserMenu && (
            <div className="dropdown topnav-user-dropdown">
              <button
                onClick={() => { openModal('settings'); setShowUserMenu(false); }}
                className="dropdown-item"
              >
                <Settings className="w-4 h-4" aria-hidden="true" />
                <span className="text-sm">Settings</span>
              </button>
              <hr className="dropdown-divider" />
              <button
                onClick={() => { /* logout logic */ setShowUserMenu(false); }}
                className="dropdown-item dropdown-item-danger"
              >
                <LogOut className="w-4 h-4" aria-hidden="true" />
                <span className="text-sm">Sign Out</span>
              </button>
            </div>
          )}
        </div>

        {/* Global Loading Indicator */}
        {globalLoading && (
          <div className="topnav-loading">
            <RotateCcw className="w-3 h-3 animate-spin" aria-hidden="true" />
            <span className="text-body-xs font-medium">Loading...</span>
          </div>
        )}
      </div>
    </header>
  );
}