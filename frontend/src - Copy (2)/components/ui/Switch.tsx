/** Switch Component */

import type { InputHTMLAttributes } from 'react';
import { forwardRef } from 'react';
import { cn } from '../../utils/cn';

interface SwitchProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'size' | 'onChange'> {
  label?: string;
  checked?: boolean;
  onChange?: (checked: boolean) => void;
  disabled?: boolean;
  size?: 'sm' | 'md' | 'lg';
}

export const Switch = forwardRef<HTMLInputElement, SwitchProps>(
  ({ label, checked, onChange, disabled, size = 'md', className, id, ...props }, ref) => {
    const sizes = {
      sm: 'switch-sm',
      md: 'switch-md',
      lg: 'switch-lg',
    };

    return (
      <label className={cn('flex items-center gap-3 cursor-pointer select-none', className)}>
        <span className="relative inline-flex shrink-0" role="switch" aria-checked={checked} aria-disabled={disabled}>
          <input
            ref={ref}
            type="checkbox"
            checked={checked}
            onChange={(e) => onChange?.(e.target.checked)}
            disabled={disabled}
            className="sr-only peer"
            id={id}
            {...props}
          />
          <span
            className={cn(
              'switch-track block rounded-full bg-input-bg border border-border-primary transition-colors duration-200',
              'peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-brand peer-focus:ring-offset-2 peer-focus:ring-offset-base',
              'disabled:opacity-50 disabled:cursor-not-allowed',
              'peer-checked:bg-brand peer-checked:border-brand',
              sizes[size]
            )}
            aria-hidden="true"
          >
            <span
              className={cn(
                'switch-thumb block rounded-full bg-white shadow-lg transition-transform duration-200',
                'peer-checked:translate-x-full',
                sizes[size] === 'switch-sm' && 'w-4 h-4',
                sizes[size] === 'switch-md' && 'w-5 h-5',
                sizes[size] === 'switch-lg' && 'w-6 h-6',
                sizes[size] === 'switch-sm' && 'translate-x-4',
                sizes[size] === 'switch-md' && 'translate-x-5',
                sizes[size] === 'switch-lg' && 'translate-x-7',
              )}
              aria-hidden="true"
            />
          </span>
        </span>
        {label && <span className="text-sm text-text-primary">{label}</span>}
      </label>
    );
  }
);

Switch.displayName = 'Switch';