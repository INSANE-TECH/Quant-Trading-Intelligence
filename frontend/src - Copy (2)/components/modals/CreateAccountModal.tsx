/** Create Account Modal Component */

import { useState } from 'react';
import { X, Loader2 } from 'lucide-react';
import { useCreateAccount } from '@api/hooks';
import { Button } from '../ui/Button';
import { Input } from '../ui/Input';
import { Select } from '../ui/Select';
import { Card, CardHeader, CardTitle, CardContent } from '../ui/Card';
import { useModalActions } from '@store/appStore';
import type { AccountCreateRequest } from '../../types/api';

export function CreateAccountModal() {
  const { closeModal } = useModalActions();
  const createAccountMutation = useCreateAccount();
  const [formData, setFormData] = useState<AccountCreateRequest>({
    name: '',
    initial_equity: '100000',
    currency: 'USD',
    leverage: '1',
  });

  const [errors, setErrors] = useState<Partial<AccountCreateRequest>>({});

  const validateForm = (): boolean => {
    const newErrors: Partial<AccountCreateRequest> = {};

    if (!formData.name.trim()) {
      newErrors.name = 'Account name is required';
    }

    const equity = parseFloat(formData.initial_equity);
    if (!formData.initial_equity.trim() || isNaN(equity) || equity < 1000) {
      newErrors.initial_equity = 'Initial capital must be at least 1,000';
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!validateForm()) return;

    try {
      await createAccountMutation.mutateAsync(formData);
      closeModal();
    } catch (error) {
      // Error is handled by the mutation hook and will show in the toast
      console.error('Failed to create account:', error);
    }
  };

  const handleChange = (field: keyof AccountCreateRequest, value: string) => {
    setFormData(prev => ({ ...prev, [field]: value }));
    if (errors[field]) {
      setErrors(prev => ({ ...prev, [field]: undefined }));
    }
  };

  const handleClose = () => {
    closeModal();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={handleClose}>
      <Card variant="elevated" className="w-full max-w-md" onClick={(e) => e.stopPropagation()}>
        <CardHeader className="flex items-center justify-between">
          <CardTitle>Create Paper Trading Account</CardTitle>
          <button
            onClick={handleClose}
            className="p-1 rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-tertiary transition-colors focus:outline-none focus:ring-2 focus:ring-accent-blue"
            aria-label="Close modal"
          >
            <X className="w-5 h-5" aria-hidden="true" />
          </button>
        </CardHeader>
        <form onSubmit={handleSubmit}>
          <CardContent className="space-y-4">
            <Input
              label="Account Name"
              placeholder="My Trading Account"
              value={formData.name}
              onChange={(e) => handleChange('name', e.target.value)}
              error={errors.name}
              required
              autoFocus
            />

            <Select
              label="Currency"
              options={[
                { value: 'USD', label: 'USD - US Dollar' },
                { value: 'EUR', label: 'EUR - Euro' },
                { value: 'GBP', label: 'GBP - British Pound' },
              ]}
              value={formData.currency}
              onChange={(value) => handleChange('currency', value)}
              placeholder="Select currency"
            />

            <Select
              label="Leverage"
              options={[
                { value: '1', label: '1x (Cash Account)' },
                { value: '2', label: '2x Margin' },
                { value: '4', label: '4x Margin' },
              ]}
              value={formData.leverage}
              onChange={(value) => handleChange('leverage', value)}
              placeholder="Select leverage"
            />

            <Input
              label="Initial Capital"
              type="number"
              min="1000"
              step="1000"
              value={formData.initial_equity}
              onChange={(e) => handleChange('initial_equity', e.target.value)}
              error={errors.initial_equity}
              required
            />

            <div className="flex justify-end gap-2 pt-4 border-t border-border">
              <Button type="button" variant="ghost" onClick={handleClose} disabled={createAccountMutation.isPending}>
                Cancel
              </Button>
              <Button type="submit" disabled={createAccountMutation.isPending}>
                {createAccountMutation.isPending ? (
                  <>
                    <Loader2 className="w-4 h-4 mr-1 animate-spin" aria-hidden="true" />
                    Creating...
                  </>
                ) : (
                  'Create Account'
                )}
              </Button>
            </div>
          </CardContent>
        </form>
      </Card>
    </div>
  );
}