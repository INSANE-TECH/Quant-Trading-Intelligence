/** Main Application Layout */

import { AppShell } from '../components/layout/AppShell';
import type { ReactNode } from 'react';

interface MainLayoutProps {
  children?: ReactNode;
}

export function MainLayout({ children }: MainLayoutProps) {
  return <AppShell>{children}</AppShell>;
}