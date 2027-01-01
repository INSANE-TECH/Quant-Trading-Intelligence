/** Badge Component */

import type { HTMLAttributes } from 'react';
import { forwardRef } from 'react';
import { cn } from '../../utils/cn';

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: 'default' | 'success' | 'warning' | 'danger' | 'info' | 'neutral';
  size?: 'sm' | 'md' | 'lg';
  dot?: boolean;
}

export const Badge = forwardRef<HTMLSpanElement, BadgeProps>(
  ({ className, variant = 'default', size = 'md', dot = false, children, ...props }, ref) => {
    const baseStyles = 'badge inline-flex items-center font-medium rounded-full';

    const variantStyles = {
      default: 'badge-default',
      success: 'badge-success',
      warning: 'badge-warning',
      danger: 'badge-danger',
      info: 'badge-info',
      neutral: 'badge-neutral',
    };

    const sizeStyles = {
      sm: 'badge-sm',
      md: 'badge-md',
      lg: 'badge-lg',
    };

    return (
      <span
        ref={ref}
        className={cn(baseStyles, variantStyles[variant], sizeStyles[size], className)}
        {...props}
      >
        {dot && (
          <span
            className={cn(
              'badge-dot rounded-full flex-shrink-0',
              size === 'sm' && 'w-1.5 h-1.5',
              size === 'md' && 'w-2 h-2',
              size === 'lg' && 'w-2.5 h-2.5',
              variant === 'success' && 'bg-profit',
              variant === 'warning' && 'bg-warning',
              variant === 'danger' && 'bg-loss',
              variant === 'info' && 'bg-brand',
              variant === 'default' && 'bg-text-muted',
              variant === 'neutral' && 'bg-border-primary',
            )}
            aria-hidden="true"
          />
        )}
        {children}
      </span>
    );
  }
);

Badge.displayName = 'Badge';

// Status Badge - specialized for order/position statuses
export interface StatusBadgeProps {
  status: string;
  size?: 'sm' | 'md' | 'lg';
}

export function StatusBadge({ status, size = 'md' }: StatusBadgeProps) {
  const statusConfig: Record<string, { variant: BadgeProps['variant']; label: string; dot: boolean }> = {
    // Order statuses
    open: { variant: 'info', label: 'Open', dot: true },
    filled: { variant: 'success', label: 'Filled', dot: true },
    partial: { variant: 'warning', label: 'Partial', dot: true },
    cancelled: { variant: 'neutral', label: 'Cancelled', dot: false },
    rejected: { variant: 'danger', label: 'Rejected', dot: false },
    pending: { variant: 'warning', label: 'Pending', dot: true },

    // Position statuses
    long: { variant: 'success', label: 'Long', dot: true },
    short: { variant: 'danger', label: 'Short', dot: true },
    closed: { variant: 'neutral', label: 'Closed', dot: false },

    // Risk statuses
    ok: { variant: 'success', label: 'OK', dot: true },
    warning: { variant: 'warning', label: 'Warning', dot: true },
    breach: { variant: 'danger', label: 'Breach', dot: true },
    halted: { variant: 'danger', label: 'Halted', dot: false },

    // Account statuses
    active: { variant: 'success', label: 'Active', dot: true },
    inactive: { variant: 'neutral', label: 'Inactive', dot: false },
    suspended: { variant: 'warning', label: 'Suspended', dot: true },
  };

  const config = statusConfig[status.toLowerCase()] || { variant: 'default', label: status, dot: false };

  return <Badge variant={config.variant} size={size} dot={config.dot}>{config.label}</Badge>;
}