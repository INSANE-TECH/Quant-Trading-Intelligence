/** Application State Store (Zustand) */

import { create } from 'zustand';
import { useShallow } from 'zustand/react/shallow';
import { persist, createJSONStorage } from 'zustand/middleware';
import type { AccountResponse } from '../types/api';

// App State Interface
interface AppState {
  // Sidebar
  sidebarOpen: boolean;
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
  setSidebarOpen: (open: boolean) => void;
  setSidebarCollapsed: (collapsed: boolean) => void;

  // Selected Account
  selectedAccountId: string | null;
  selectedAccount: AccountResponse | null;
  setSelectedAccount: (account: AccountResponse | null) => void;
  clearSelectedAccount: () => void;

  // Theme
  theme: 'dark' | 'light' | 'system';
  setTheme: (theme: 'dark' | 'light' | 'system') => void;

  // Notifications
  notifications: Array<{
    id: string;
    type: 'success' | 'error' | 'warning' | 'info';
    title: string;
    message?: string;
    duration?: number;
    read?: boolean;
  }>;
  addNotification: (notification: Omit<AppState['notifications'][0], 'id'>) => void;
  removeNotification: (id: string) => void;
  clearNotifications: () => void;
  markNotificationRead: (id: string) => void;

  // Connection Status
  connectionStatus: 'connected' | 'disconnected' | 'checking';
  setConnectionStatus: (status: 'connected' | 'disconnected' | 'checking') => void;

  // Loading States
  globalLoading: boolean;
  setGlobalLoading: (loading: boolean) => void;

  // Modal State
  activeModal: string | null;
  openModal: (modalId: string) => void;
  closeModal: () => void;

  // Keyboard Shortcuts
  shortcutsEnabled: boolean;
  setShortcutsEnabled: (enabled: boolean) => void;

  // Layout Preferences
  layoutDensity: 'comfortable' | 'compact';
  setLayoutDensity: (density: 'comfortable' | 'compact') => void;

  // Chart Preferences
  chartTimeframe: string;
  setChartTimeframe: (timeframe: string) => void;

  chartType: 'candlestick' | 'line' | 'area';
  setChartType: (type: 'candlestick' | 'line' | 'area') => void;
}

// Initial State
const initialState = {
  sidebarOpen: true,
  sidebarCollapsed: false,
  selectedAccountId: null,
  selectedAccount: null,
  theme: 'dark' as const,
  notifications: [],
  connectionStatus: 'checking' as const,
  globalLoading: false,
  activeModal: null,
  shortcutsEnabled: true,
  layoutDensity: 'comfortable' as const,
  chartTimeframe: '1D',
  chartType: 'candlestick' as const,
};

// Create store with persistence
export const useAppStore = create<AppState>()(
  persist(
    (set, get) => ({
      ...initialState,

      // Sidebar
      toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),
      setSidebarOpen: (open: boolean) => set({ sidebarOpen: open }),
      setSidebarCollapsed: (collapsed: boolean) => set({ sidebarCollapsed: collapsed }),

      // Selected Account
      setSelectedAccount: (account: AccountResponse | null) => set({
        selectedAccount: account,
        selectedAccountId: account?.id || null
      }),
      clearSelectedAccount: () => set({ selectedAccount: null, selectedAccountId: null }),

      // Theme
      setTheme: (theme: 'dark' | 'light' | 'system') => set({ theme }),

      // Notifications
      addNotification: (notification) => {
        const id = crypto.randomUUID();
        const duration = notification.duration ?? 5000;
        set((state) => ({
          notifications: [...state.notifications, { ...notification, id, read: false }]
        }));

        if (duration > 0) {
          setTimeout(() => {
            get().removeNotification(id);
          }, duration);
        }
      },
      removeNotification: (id: string) => set((state) => ({
        notifications: state.notifications.filter((n) => n.id !== id)
      })),
      clearNotifications: () => set({ notifications: [] }),
      markNotificationRead: (id: string) => set((state) => ({
        notifications: state.notifications.map((n) => n.id === id ? { ...n, read: true } : n)
      })),

      // Connection Status
      setConnectionStatus: (status: 'connected' | 'disconnected' | 'checking') =>
        set({ connectionStatus: status }),

      // Global Loading
      setGlobalLoading: (loading: boolean) => set({ globalLoading: loading }),

      // Modal
      openModal: (modalId: string) => set({ activeModal: modalId }),
      closeModal: () => set({ activeModal: null }),

      // Shortcuts
      setShortcutsEnabled: (enabled: boolean) => set({ shortcutsEnabled: enabled }),

      // Layout
      setLayoutDensity: (density: 'comfortable' | 'compact') => set({ layoutDensity: density }),

      // Chart
      setChartTimeframe: (timeframe: string) => set({ chartTimeframe: timeframe }),
      setChartType: (type: 'candlestick' | 'line' | 'area') => set({ chartType: type }),
    }),
    {
      name: 'quant-trading-app-state',
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({
        sidebarCollapsed: state.sidebarCollapsed,
        theme: state.theme,
        shortcutsEnabled: state.shortcutsEnabled,
        layoutDensity: state.layoutDensity,
        chartTimeframe: state.chartTimeframe,
        chartType: state.chartType,
      }),
    }
  )
);

// Selector hooks for better performance
export const useSidebarOpen = () => useAppStore((state) => state.sidebarOpen);
export const useSidebarCollapsed = () => useAppStore((state) => state.sidebarCollapsed);
export const useSelectedAccount = () => useAppStore((state) => state.selectedAccount);
export const useSelectedAccountId = () => useAppStore((state) => state.selectedAccountId);
export const useTheme = () => useAppStore((state) => state.theme);
export const useNotifications = () => useAppStore((state) => state.notifications);
export const useConnectionStatus = () => useAppStore((state) => state.connectionStatus);
export const useGlobalLoading = () => useAppStore((state) => state.globalLoading);
export const useActiveModal = () => useAppStore((state) => state.activeModal);
export const useShortcutsEnabled = () => useAppStore((state) => state.shortcutsEnabled);
export const useLayoutDensity = () => useAppStore((state) => state.layoutDensity);
export const useChartTimeframe = () => useAppStore((state) => state.chartTimeframe);
export const useChartType = () => useAppStore((state) => state.chartType);

// Action hooks
// NOTE: `useShallow` is required here. These selectors return a new object
// literal; without shallow comparison Zustand v5 hands `useSyncExternalStore`
// a fresh snapshot every render, which triggers "getSnapshot should be cached"
// and an infinite update loop.
export const useSidebarActions = () => useAppStore(useShallow((state) => ({
  toggleSidebar: state.toggleSidebar,
  setSidebarOpen: state.setSidebarOpen,
  setSidebarCollapsed: state.setSidebarCollapsed,
})));

export const useAccountActions = () => useAppStore(useShallow((state) => ({
  setSelectedAccount: state.setSelectedAccount,
  clearSelectedAccount: state.clearSelectedAccount,
})));

export const useNotificationActions = () => useAppStore(useShallow((state) => ({
  addNotification: state.addNotification,
  removeNotification: state.removeNotification,
  clearNotifications: state.clearNotifications,
  markNotificationRead: state.markNotificationRead,
})));

export const useModalActions = () => useAppStore(useShallow((state) => ({
  openModal: state.openModal,
  closeModal: state.closeModal,
})));

export const useLayoutActions = () => useAppStore(useShallow((state) => ({
  setLayoutDensity: state.setLayoutDensity,
  setChartTimeframe: state.setChartTimeframe,
  setChartType: state.setChartType,
})));

// Theme actions hook (for setTheme without object selector)
export const useThemeActions = () => useAppStore(useShallow((state) => ({
  setTheme: state.setTheme,
})));