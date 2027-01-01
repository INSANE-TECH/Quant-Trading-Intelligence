/** Tabs Component */

import type { ReactNode } from 'react';
import { createContext, useContext, useState, useId } from 'react';
import { cn } from '../../utils/cn';

interface TabsContextValue {
  activeTab: string;
  setActiveTab: (tab: string) => void;
  tabsId: string;
}

const TabsContext = createContext<TabsContextValue | null>(null);

function useTabsContext() {
  const context = useContext(TabsContext);
  if (!context) {
    throw new Error('Tabs components must be used within a Tabs component');
  }
  return context;
}

interface TabsProps {
  children: ReactNode;
  defaultValue?: string;
  value?: string;
  onChange?: (value: string) => void;
  className?: string;
  orientation?: 'horizontal' | 'vertical';
}

export function Tabs({ children, defaultValue, value, onChange, className, orientation = 'horizontal' }: TabsProps) {
  const tabsId = useId();
  const isControlled = value !== undefined;
  const [uncontrolledValue, setUncontrolledValue] = useState(defaultValue || '');
  const activeTab = isControlled ? value : uncontrolledValue;

  const setActiveTab = (tab: string) => {
    if (!isControlled) {
      setUncontrolledValue(tab);
    }
    onChange?.(tab);
  };

  return (
    <TabsContext.Provider value={{ activeTab, setActiveTab, tabsId }}>
      <div
        className={cn(
          'w-full',
          orientation === 'vertical' && 'flex',
          className
        )}
        data-tabs-id={tabsId}
      >
        {children}
      </div>
    </TabsContext.Provider>
  );
}

interface TabsListProps {
  children: ReactNode;
  className?: string;
  'aria-label'?: string;
}

export function TabsList({ children, className, 'aria-label': ariaLabel }: TabsListProps) {
  const { tabsId } = useTabsContext();

  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={cn(
        'tabs-list flex gap-1 bg-bg-tertiary rounded-lg p-1',
        className
      )}
      data-tabs-list={tabsId}
    >
      {children}
    </div>
  );
}

interface TabsTriggerProps {
  children: ReactNode;
  value: string;
  disabled?: boolean;
  className?: string;
  icon?: ReactNode;
}

export function TabsTrigger({ children, value, disabled, className, icon }: TabsTriggerProps) {
  const { activeTab, setActiveTab, tabsId } = useTabsContext();
  const isActive = activeTab === value;

  return (
    <button
      role="tab"
      aria-selected={isActive}
      aria-controls={`${tabsId}-panel-${value}`}
      id={`${tabsId}-tab-${value}`}
      tabIndex={isActive ? 0 : -1}
      disabled={disabled}
      onClick={() => !disabled && setActiveTab(value)}
      className={cn(
        'tabs-trigger flex items-center gap-2 px-4 py-2.5 rounded-md text-sm font-medium transition-colors',
        'focus:outline-none focus:ring-2 focus:ring-brand focus:ring-offset-2 focus:ring-offset-base',
        'disabled:opacity-50 disabled:cursor-not-allowed',
        isActive
          ? 'tabs-trigger-active bg-base text-text-primary shadow-sm'
          : 'tabs-trigger-inactive text-text-muted hover:text-text-primary',
        className
      )}
      data-tabs-trigger={value}
    >
      {icon && <span className="w-4 h-4 flex-shrink-0">{icon}</span>}
      {children}
    </button>
  );
}

interface TabsContentProps {
  children: ReactNode;
  value: string;
  className?: string;
}

export function TabsContent({ children, value, className }: TabsContentProps) {
  const { activeTab, tabsId } = useTabsContext();
  const isActive = activeTab === value;

  if (!isActive) return null;

  return (
    <div
      role="tabpanel"
      aria-labelledby={`${tabsId}-tab-${value}`}
      id={`${tabsId}-panel-${value}`}
      tabIndex={0}
      className={cn('tabs-content mt-4 animate-fade-in', className)}
      data-tabs-content={value}
    >
      {children}
    </div>
  );
}