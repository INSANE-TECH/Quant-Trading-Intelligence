import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';

/**
 * UI state types
 */
export type ThemeMode = 'light' | 'dark' | 'system';

export interface UIState {
  // Sidebar
  sidebarOpen: boolean;
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
  setSidebarOpen: (open: boolean) => void;
  setSidebarCollapsed: (collapsed: boolean) => void;

  // Theme
  theme: ThemeMode;
  setTheme: (theme: ThemeMode) => void;
  initializeTheme: () => void;

  // Notifications
  notificationsEnabled: boolean;
  setNotificationsEnabled: (enabled: boolean) => void;

  // Selected account (for paper trading)
  selectedAccountId: string | null;
  setSelectedAccountId: (id: string | null) => void;

  // Modals
  modals: Record<string, boolean>;
  openModal: (key: string) => void;
  closeModal: (key: string) => void;
  toggleModal: (key: string) => void;
  isModalOpen: (key: string) => boolean;

  // Command palette
  commandPaletteOpen: boolean;
  setCommandPaletteOpen: (open: boolean) => void;
}

/**
 * UI store for global UI state
 * Persists sidebar, theme, and notification preferences
 */
export const useUIStore = create<UIState>()(
  persist(
    (set, get) => ({
      // Sidebar
      sidebarOpen: true,
      sidebarCollapsed: false,
      toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),
      setSidebarOpen: (open) => set({ sidebarOpen: open }),
      setSidebarCollapsed: (collapsed) => set({ sidebarCollapsed: collapsed }),

      // Theme
      theme: 'system',
      setTheme: (theme) => set({ theme }),
      initializeTheme: () => {
        // Theme is already loaded from localStorage via persist
        // Apply to document
        const { theme } = get();
        const root = document.documentElement;
        root.setAttribute('data-theme', theme);

        if (theme === 'dark') {
          root.classList.add('dark');
          root.classList.remove('light');
        } else if (theme === 'light') {
          root.classList.add('light');
          root.classList.remove('dark');
        } else {
          // System theme - check media query
          const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
          root.classList.add(prefersDark ? 'dark' : 'light');
          root.classList.remove(prefersDark ? 'light' : 'dark');
        }
      },

      // Notifications
      notificationsEnabled: true,
      setNotificationsEnabled: (enabled) => set({ notificationsEnabled: enabled }),

      // Selected account
      selectedAccountId: null,
      setSelectedAccountId: (id) => set({ selectedAccountId: id }),

      // Modals
      modals: {},
      openModal: (key) => set((state) => ({ modals: { ...state.modals, [key]: true } })),
      closeModal: (key) => set((state) => ({ modals: { ...state.modals, [key]: false } })),
      toggleModal: (key) => set((state) => ({ modals: { ...state.modals, [key]: !state.modals[key] } })),
      isModalOpen: (key) => get().modals[key] === true,

      // Command palette
      commandPaletteOpen: false,
      setCommandPaletteOpen: (open) => set({ commandPaletteOpen: open }),
    }),
    {
      name: 'ui-storage',
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({
        sidebarCollapsed: state.sidebarCollapsed,
        theme: state.theme,
        notificationsEnabled: state.notificationsEnabled,
        selectedAccountId: state.selectedAccountId,
      }),
    }
  )
);