
/** Card Component */

import type { HTMLAttributes, CSSProperties } from 'react';
import { forwardRef } from 'react';
import { cn } from '../../utils/cn';

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  variant?: 'default' | 'elevated' | 'outlined' | 'glass';
  padding?: 'none' | 'sm' | 'md' | 'lg';
  hover?: boolean;
}

export const Card = forwardRef<HTMLDivElement, CardProps>(
  (
    {
      className,
      variant = 'default',
      padding = 'md',
      hover = false,
      children,
      style,
      ...props
    },
    ref
  ) => {
    const variantStyles: Record<NonNullable<CardProps['variant']>, string> = {
      default: '',
      elevated: 'elevated',
      outlined: 'outlined',
      glass: 'glass',
    };

    const paddingStyles: Record<NonNullable<CardProps['padding']>, string> = {
      none: '',
      sm: 'p-4',
      md: 'p-5 sm:p-6',
      lg: 'p-6 sm:p-8',
    };

    const hoverStyles = hover
      ? 'hover:shadow-lg hover:border-border-secondary hover:-translate-y-0.5'
      : '';

    const cardStyle: CSSProperties = {
      borderRadius: '22px',
      ...style,
    };

    return (
      <div
        ref={ref}
        className={cn(
          'card w-full min-w-0 transition-all duration-200',
          variantStyles[variant],
          paddingStyles[padding],
          hoverStyles,
          className
        )}
        style={cardStyle}
        {...props}
      >
        {children}
      </div>
    );
  }
);

Card.displayName = 'Card';

export interface CardHeaderProps extends HTMLAttributes<HTMLDivElement> {}

export const CardHeader = forwardRef<HTMLDivElement, CardHeaderProps>(
  ({ className, children, ...props }, _ref) => (
    <div
      className={cn('mb-4 min-w-0', className)}
      {...props}
    >
      {children}
    </div>
  )
);

CardHeader.displayName = 'CardHeader';

export interface CardTitleProps extends HTMLAttributes<HTMLHeadingElement> {}

export const CardTitle = forwardRef<HTMLHeadingElement, CardTitleProps>(
  ({ className, children, ...props }, ref) => (
    <h3
      ref={ref}
      className={cn('text-lg font-semibold text-text-primary', className)}
      {...props}
    >
      {children}
    </h3>
  )
);

CardTitle.displayName = 'CardTitle';

export interface CardDescriptionProps extends HTMLAttributes<HTMLParagraphElement> {}

export const CardDescription = forwardRef<HTMLParagraphElement, CardDescriptionProps>(
  ({ className, children, ...props }, _ref) => (
    <p
      className={cn('text-sm text-text-muted mt-1', className)}
      {...props}
    >
      {children}
    </p>
  )
);

CardDescription.displayName = 'CardDescription';

export interface CardContentProps extends HTMLAttributes<HTMLDivElement> {}

export const CardContent = forwardRef<HTMLDivElement, CardContentProps>(
  ({ className, children, ...props }, _ref) => (
    <div
      className={cn('min-w-0', className)}
      {...props}
    >
      {children}
    </div>
  )
);

CardContent.displayName = 'CardContent';

export interface CardFooterProps extends HTMLAttributes<HTMLDivElement> {}

export const CardFooter = forwardRef<HTMLDivElement, CardFooterProps>(
  ({ className, children, ...props }, _ref) => (
    <div
      className={cn(
        'mt-4 pt-4 border-t border-border-primary flex items-center gap-2',
        className
      )}
      {...props}
    />
  )
);

CardFooter.displayName = 'CardFooter';
