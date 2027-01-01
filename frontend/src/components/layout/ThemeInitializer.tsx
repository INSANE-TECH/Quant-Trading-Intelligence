import { useEffect } from 'react';
import { useUIStore } from '../../store/uiStore';

/**
 * ThemeInitializer - Initializes the theme on app load
 * Reads from localStorage and applies the theme to the document
 * Must run before any other components render to prevent flash
 */
export function ThemeInitializer(): null {
  const theme = useUIStore((state) => state.theme);
  const initializeTheme = useUIStore((state) => state.initializeTheme);

  useEffect(() => {
    // Initialize theme from localStorage or system preference
    initializeTheme();
  }, [initializeTheme]);

  useEffect(() => {
    // Apply theme to document element
    const root = document.documentElement;
    root.setAttribute('data-theme', theme);

    // Also set a class for CSS-in-JS compatibility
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
  }, [theme]);

  // This component doesn't render anything
  return null;
}