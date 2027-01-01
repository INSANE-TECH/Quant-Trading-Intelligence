import { useEffect, useState } from 'react';
import { useToastStore } from '../../store/toastStore';
import { useShallow } from 'zustand/react/shallow';
import { X, CheckCircle, AlertCircle, AlertTriangle, Info } from 'lucide-react';
import { cn } from '../../utils/cn';

/**
 * Toast notification component
 */
interface Toast {
  id: string;
  type: 'success' | 'error' | 'warning' | 'info';
  title: string;
  message?: string;
  duration?: number;
  action?: {
    label: string;
    onClick: () => void;
  };
}

function ToastItem({ toast, onClose }: { toast: Toast; onClose: (id: string) => void }) {
  const icons = {
    success: CheckCircle,
    error: AlertCircle,
    warning: AlertTriangle,
    info: Info,
  };

  const variantClasses = {
    success: 'toast-success',
    error: 'toast-error',
    warning: 'toast-warning',
    info: 'toast-info',
  };

  const iconClasses = {
    success: 'text-profit',
    error: 'text-loss',
    warning: 'text-warning',
    info: 'text-brand',
  };

  const Icon = icons[toast.type];

  useEffect(() => {
    const duration = toast.duration ?? 5000;
    if (duration > 0) {
      const timer = setTimeout(() => onClose(toast.id), duration);
      return () => clearTimeout(timer);
    }
  }, [toast, onClose]);

  return (
    <div
      className={cn('toast', variantClasses[toast.type], 'animate-slide-in-right')}
      role="alert"
      aria-live="polite"
    >
      <div className="flex-1 min-w-0">
        <Icon className={cn('w-5 h-5 flex-shrink-0', iconClasses[toast.type])} />
      </div>
      <div className="flex-1 min-w-0">
        <p className="font-medium text-text-primary">{toast.title}</p>
        {toast.message && (
          <p className="text-text-secondary text-sm mt-0.5">{toast.message}</p>
        )}
      </div>
      {toast.action && (
        <button
          onClick={toast.action.onClick}
          className={cn('btn btn-ghost btn-sm text-text-secondary hover:text-text-primary')}
        >
          {toast.action.label}
        </button>
      )}
      <button
        onClick={() => onClose(toast.id)}
        className={cn('btn btn-ghost btn-icon btn-sm text-text-tertiary hover:text-text-primary')}
        aria-label="Dismiss notification"
      >
        <X className="w-4 h-4" />
      </button>
    </div>
  );
}

/**
 * Toaster - Renders all active toast notifications
 * Should be placed at the root of the app
 */
export function Toaster() {
  const { toasts, removeToast } = useToastStore(useShallow((state) => ({
    toasts: state.toasts,
    removeToast: state.removeToast
  })));
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  if (!mounted) {
    return null; // Prevent SSR mismatch
  }

  if (toasts.length === 0) {
    return null;
  }

  return (
    <div className="toast-container" aria-live="polite" aria-atomic="true">
      {toasts.map((toast) => (
        <ToastItem key={toast.id} toast={toast} onClose={removeToast} />
      ))}
    </div>
  );
}