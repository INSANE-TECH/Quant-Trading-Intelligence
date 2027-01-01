/** Theme Provider - Manages theme state and applies to document */

import { createContext, useContext, useEffect, useState, useCallback } from 'react';
import { useAppStore } from '../../store/appStore';

type Theme = 'dark' | 'light' | 'system';

interface ThemeContextValue {
  theme: Theme;
  resolvedTheme: 'dark' | 'light';
  setTheme: (theme: Theme) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

export function useThemeContext() {
  const context = useContext(ThemeContext);
  if (!context) {
    throw new Error('useThemeContext must be used within a ThemeProvider');
  }
  return context;
}

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const storedTheme = useAppStore((state) => state.theme);
  const setThemeAction = useAppStore((state) => state.setTheme);
  const [mounted, setMounted] = useState(false);
  const [resolvedTheme, setResolvedTheme] = useState<'dark' | 'light'>('dark');

  // Resolve system theme
  const resolveTheme = useCallback((theme: Theme): 'dark' | 'light' => {
    if (theme === 'system') {
      return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    }
    return theme;
  }, []);

  // Apply theme to document
  const applyTheme = useCallback((theme: Theme) => {
    const resolved = resolveTheme(theme);
    setResolvedTheme(resolved);
    document.documentElement.setAttribute('data-theme', resolved);
    document.documentElement.style.colorScheme = resolved;
  }, [resolveTheme]);

  // Initialize on mount
  useEffect(() => {
    setMounted(true);
    applyTheme(storedTheme);
  }, [storedTheme, applyTheme]);

  // Listen for system theme changes
  useEffect(() => {
    if (!mounted) return;
    if (storedTheme !== 'system') return;

    const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
    const handleChange = (e: MediaQueryListEvent) => {
      const resolved = e.matches ? 'dark' : 'light';
      setResolvedTheme(resolved);
      document.documentElement.setAttribute('data-theme', resolved);
      document.documentElement.style.colorScheme = resolved;
    };

    mediaQuery.addEventListener('change', handleChange);
    return () => mediaQuery.removeEventListener('change', handleChange);
  }, [storedTheme, mounted]);

  const setTheme = useCallback((theme: Theme) => {
    setThemeAction(theme);
  }, [setThemeAction]);

  const toggleTheme = useCallback(() => {
    const themes: Theme[] = ['dark', 'light', 'system'];
    const currentIndex = themes.indexOf(storedTheme);
    const nextIndex = (currentIndex + 1) % themes.length;
    setThemeAction(themes[nextIndex]);
  }, [storedTheme, setThemeAction]);

  if (!mounted) {
    return (
      <ThemeContext.Provider value={{ theme: 'system', resolvedTheme: 'dark', setTheme: () => {}, toggleTheme: () => {} }}>
        {children}
      </ThemeContext.Provider>
    );
  }

  return (
    <ThemeContext.Provider value={{ theme: storedTheme, resolvedTheme, setTheme, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}