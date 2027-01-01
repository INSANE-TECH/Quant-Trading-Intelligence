import { create } from 'zustand';
import { v4 as uuidv4 } from 'uuid';

/**
 * Toast notification type
 */
export interface Toast {
  id: string;
  type: 'success' | 'error' | 'warning' | 'info';
  title: string;
  message?: string;
  duration?: number; // 0 = persistent, default 5000ms
  action?: {
    label: string;
    onClick: () => void;
  };
}

interface ToastState {
  toasts: Toast[];
  addToast: (toast: Omit<Toast, 'id'>) => string;
  removeToast: (id: string) => void;
  clearToasts: () => void;
}

/**
 * Toast store for global notifications
 * Uses Zustand for lightweight state management
 */
export const useToastStore = create<ToastState>((set) => ({
  toasts: [],

  addToast: (toast) => {
    const id = uuidv4();
    const newToast = { ...toast, id };
    set((state) => ({ toasts: [...state.toasts, newToast] }));
    return id;
  },

  removeToast: (id) => {
    set((state) => ({ toasts: state.toasts.filter((t) => t.id !== id) }));
  },

  clearToasts: () => {
    set({ toasts: [] });
  },
}));

/**
 * Convenience functions for common toast types
 */
export const toast = {
  success: (title: string, message?: string, duration?: number) =>
    useToastStore.getState().addToast({ type: 'success', title, message, duration }),

  error: (title: string, message?: string, duration?: number) =>
    useToastStore.getState().addToast({ type: 'error', title, message, duration }),

  warning: (title: string, message?: string, duration?: number) =>
    useToastStore.getState().addToast({ type: 'warning', title, message, duration }),

  info: (title: string, message?: string, duration?: number) =>
    useToastStore.getState().addToast({ type: 'info', title, message, duration }),

  promise: <T,>(
    promise: Promise<T>,
    messages: {
      loading: string;
      success: string | ((result: T) => string);
      error: string | ((error: Error) => string);
    }
  ) => {
    const id = useToastStore.getState().addToast({
      type: 'info',
      title: messages.loading,
      duration: 0, // Persistent until resolved
    });

    promise
      .then((result) => {
        useToastStore.getState().removeToast(id);
        const successMessage = typeof messages.success === 'function'
          ? messages.success(result)
          : messages.success;
        useToastStore.getState().addToast({
          type: 'success',
          title: successMessage,
        });
      })
      .catch((error) => {
        useToastStore.getState().removeToast(id);
        const errorMessage = typeof messages.error === 'function'
          ? messages.error(error)
          : messages.error;
        useToastStore.getState().addToast({
          type: 'error',
          title: errorMessage,
        });
      });

    return promise;
  },
};