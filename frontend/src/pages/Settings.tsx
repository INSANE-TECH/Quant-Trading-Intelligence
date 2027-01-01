/** Settings Page */

import { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@components/ui/Card';
import { Button } from '@components/ui/Button';
import { Input } from '@components/ui/Input';
import { Select } from '@components/ui/Select';
import { Switch } from '@components/ui/Switch';
import { Table } from '@components/ui/Table';
import { Badge } from '@components/ui/Badge';
import {
  Settings as SettingsIcon,
  Bell,
  Shield,
  Key,
  Palette,
  Database,
  Download,
  Upload,
  RotateCcw,
  Trash2,
  Eye,
  EyeOff,
  AlertTriangle,
  HelpCircle,
  ExternalLink,
  Moon,
  Sun,
  Monitor,
  Save,
  Loader2,
  Zap,
  Plus,
  Check,
} from 'lucide-react';
import { cn } from '@utils/cn';

const API_ENDPOINTS = [
  { name: 'Development', url: 'http://localhost:8000', status: 'connected' },
  { name: 'Staging', url: 'https://staging-api.example.com', status: 'disconnected' },
  { name: 'Production', url: 'https://api.example.com', status: 'disconnected' },
];

const THEMES = [
  { id: 'dark', name: 'Dark', icon: Moon, description: 'Dark liquid-glass theme' },
  { id: 'light', name: 'Light', icon: Sun, description: 'Light theme (coming soon)' },
  { id: 'system', name: 'System', icon: Monitor, description: 'Follow system preference' },
];

const NOTIFICATION_TYPES = [
  { key: 'email', label: 'Email Notifications', description: 'Receive trading alerts via email' },
  { key: 'push', label: 'Push Notifications', description: 'Browser push notifications' },
  { key: 'order_fills', label: 'Order Fills', description: 'Notify when orders are filled' },
  { key: 'position_changes', label: 'Position Changes', description: 'Notify on position open/close' },
  { key: 'risk_alerts', label: 'Risk Alerts', description: 'Risk limit breaches and warnings' },
  { key: 'daily_summary', label: 'Daily Summary', description: 'End-of-day portfolio summary' },
  { key: 'backtest_complete', label: 'Backtest Complete', description: 'Notify when backtests finish' },
  { key: 'system_updates', label: 'System Updates', description: 'Platform updates and maintenance' },
];

const DEFAULT_RISK_LIMITS = [
  { key: 'max_position_size', label: 'Max Position Size (% of equity)', type: 'percentage', default: 20, min: 1, max: 100 },
  { key: 'max_sector_exposure', label: 'Max Sector Exposure (% of equity)', type: 'percentage', default: 30, min: 5, max: 100 },
  { key: 'max_single_symbol', label: 'Max Single Symbol (% of equity)', type: 'percentage', default: 10, min: 1, max: 50 },
  { key: 'max_daily_loss', label: 'Max Daily Loss (% of equity)', type: 'percentage', default: 5, min: 1, max: 20 },
  { key: 'max_drawdown', label: 'Max Drawdown (% of equity)', type: 'percentage', default: 15, min: 5, max: 50 },
  { key: 'max_leverage', label: 'Max Leverage', type: 'number', default: 2, min: 1, max: 10, step: 0.5 },
  { key: 'min_cash_reserve', label: 'Min Cash Reserve (% of equity)', type: 'percentage', default: 10, min: 0, max: 50 },
  { key: 'max_open_orders', label: 'Max Open Orders', type: 'integer', default: 50, min: 10, max: 200 },
  { key: 'max_orders_per_symbol', label: 'Max Orders Per Symbol', type: 'integer', default: 10, min: 1, max: 50 },
  { key: 'order_size_limit', label: 'Order Size Limit (% of ADV)', type: 'percentage', default: 10, min: 1, max: 100 },
];

export function Settings() {
  const [activeTab, setActiveTab] = useState<'general' | 'appearance' | 'notifications' | 'trading' | 'risk' | 'api' | 'data' | 'advanced'>('general');
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  // Settings state
  const [generalSettings, setGeneralSettings] = useState({
    default_account: 'acc_001',
    auto_refresh: true,
    refresh_interval: 30,
    confirm_actions: true,
    compact_mode: false,
    default_timezone: 'America/New_York',
    date_format: 'MM/DD/YYYY',
    number_format: 'US',
  });

  const [appearanceSettings, setAppearanceSettings] = useState({
    theme: 'dark',
    chart_theme: 'dark',
    density: 'comfortable',
    animations: true,
    reduced_motion: false,
    font_size: 'medium',
    sidebar_collapsed: false,
  });

  const [notificationSettings, setNotificationSettings] = useState({
    email: true,
    push: false,
    order_fills: true,
    position_changes: true,
    risk_alerts: true,
    daily_summary: false,
    backtest_complete: true,
    system_updates: true,
  });

  const [tradingSettings, setTradingSettings] = useState({
    default_order_type: 'limit',
    default_time_in_force: 'day',
    default_quantity: 100,
    enable_fractional: false,
    show_extended_hours: false,
    confirm_orders: true,
    confirm_cancels: true,
    quick_trade_enabled: false,
    default_slippage: 0.1,
    default_commission: 1.0,
  });

  const [riskSettings, setRiskSettings] = useState(
    DEFAULT_RISK_LIMITS.map(l => ({ ...l, value: l.default }))
  );

  const [apiSettings, setApiSettings] = useState({
    endpoints: API_ENDPOINTS,
    active_endpoint: 0,
    api_key: '',
    api_secret: '',
    timeout: 30000,
    retry_attempts: 3,
    rate_limit_buffer: 0.8,
  });

  const [dataSettings, setDataSettings] = useState({
    cache_duration: 5,
    max_candle_history: 5000,
    auto_export: false,
    export_format: 'csv',
    data_retention_days: 365,
    compress_storage: true,
  });

  const handleSave = async () => {
    setSaving(true);
    setSaved(false);
    // Simulate API call
    await new Promise(r => setTimeout(r, 1000));
    setSaving(false);
    setSaved(true);
    setTimeout(() => setSaved(false), 3000);
  };

  const handleResetTab = (tab: string) => {
    switch (tab) {
      case 'general':
        setGeneralSettings({
          default_account: 'acc_001',
          auto_refresh: true,
          refresh_interval: 30,
          confirm_actions: true,
          compact_mode: false,
          default_timezone: 'America/New_York',
          date_format: 'MM/DD/YYYY',
          number_format: 'US',
        });
        break;
      case 'appearance':
        setAppearanceSettings({
          theme: 'dark',
          chart_theme: 'dark',
          density: 'comfortable',
          animations: true,
          reduced_motion: false,
          font_size: 'medium',
          sidebar_collapsed: false,
        });
        break;
      case 'notifications':
        setNotificationSettings({
          email: true,
          push: false,
          order_fills: true,
          position_changes: true,
          risk_alerts: true,
          daily_summary: false,
          backtest_complete: true,
          system_updates: true,
        });
        break;
      case 'trading':
        setTradingSettings({
          default_order_type: 'limit',
          default_time_in_force: 'day',
          default_quantity: 100,
          enable_fractional: false,
          show_extended_hours: false,
          confirm_orders: true,
          confirm_cancels: true,
          quick_trade_enabled: false,
          default_slippage: 0.1,
          default_commission: 1.0,
        });
        break;
      case 'risk':
        setRiskSettings(DEFAULT_RISK_LIMITS.map(l => ({ ...l, value: l.default })));
        break;
      case 'api':
        setApiSettings({
          endpoints: API_ENDPOINTS,
          active_endpoint: 0,
          api_key: '',
          api_secret: '',
          timeout: 30000,
          retry_attempts: 3,
          rate_limit_buffer: 0.8,
        });
        break;
      case 'data':
        setDataSettings({
          cache_duration: 5,
          max_candle_history: 5000,
          auto_export: false,
          export_format: 'csv',
          data_retention_days: 365,
          compress_storage: true,
        });
        break;
    }
  };

  const tabs = [
    { key: 'general', label: 'General', icon: SettingsIcon },
    { key: 'appearance', label: 'Appearance', icon: Palette },
    { key: 'notifications', label: 'Notifications', icon: Bell },
    { key: 'trading', label: 'Trading', icon: Zap },
    { key: 'risk', label: 'Risk Limits', icon: Shield },
    { key: 'api', label: 'API & Keys', icon: Key },
    { key: 'data', label: 'Data & Storage', icon: Database },
    { key: 'advanced', label: 'Advanced', icon: HelpCircle },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-accent-purple/10 flex items-center justify-center">
            <SettingsIcon className="w-5 h-5 text-accent-purple" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-text-primary">Settings</h1>
            <p className="text-text-muted mt-1">Configure your trading platform preferences</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" onClick={() => handleResetTab(activeTab)}>
            <RotateCcw className="w-4 h-4 mr-1" />
            Reset Tab
          </Button>
          <Button onClick={handleSave} disabled={saving}>
            {saving ? (
              <>
                <Loader2 className="w-4 h-4 mr-1 animate-spin" />
                Saving...
              </>
            ) : (
              <>
                <Save className="w-4 h-4 mr-1" />
                Save All
              </>
            )}
          </Button>
        </div>
      </div>

      {/* Saved Toast */}
      {saved && (
        <div className="fixed top-4 right-4 z-50 animate-slide-in">
          <Card variant="elevated" className="border-accent-green/50">
            <CardContent className="flex items-center gap-3 p-4">
              <Check className="w-5 h-5 text-accent-green" />
              <span className="text-text-primary font-medium">Settings saved successfully</span>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Tab Navigation */}
      <div className="flex flex-wrap gap-1 bg-bg-tertiary rounded-lg p-1" role="tablist">
        {tabs.map(tab => (
          <button
            key={tab.key}
            role="tab"
            aria-selected={activeTab === tab.key}
            onClick={() => setActiveTab(tab.key as typeof activeTab)}
            className={cn(
              'flex items-center gap-2 px-4 py-2.5 rounded-md text-sm font-medium transition-colors',
              activeTab === tab.key
                ? 'bg-bg-primary text-text-primary shadow-sm'
                : 'text-text-muted hover:text-text-primary'
            )}
          >
            <tab.icon className="w-4 h-4" />
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      <div className="space-y-6">
        {/* General Tab */}
        {activeTab === 'general' && (
          <>
            <Card variant="default">
              <CardHeader>
                <CardTitle>General Preferences</CardTitle>
                <CardDescription>Basic application behavior and defaults</CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                  <Select
                    label="Default Account"
                    options={[
                      { value: 'acc_001', label: 'Main Trading Account' },
                      { value: 'acc_002', label: 'Conservative Portfolio' },
                      { value: 'acc_003', label: 'Aggressive Growth' },
                    ]}
                    value={generalSettings.default_account}
                    onChange={(value) => setGeneralSettings({...generalSettings, default_account: value})}
                    placeholder="Select default account"
                  />

                  <Select
                    label="Timezone"
                    options={[
                      { value: 'America/New_York', label: 'Eastern Time (ET)' },
                      { value: 'America/Chicago', label: 'Central Time (CT)' },
                      { value: 'America/Denver', label: 'Mountain Time (MT)' },
                      { value: 'America/Los_Angeles', label: 'Pacific Time (PT)' },
                      { value: 'UTC', label: 'UTC' },
                    ]}
                    value={generalSettings.default_timezone}
                    onChange={(value) => setGeneralSettings({...generalSettings, default_timezone: value})}
                    placeholder="Select timezone"
                  />

                  <Select
                    label="Date Format"
                    options={[
                      { value: 'MM/DD/YYYY', label: 'MM/DD/YYYY (US)' },
                      { value: 'DD/MM/YYYY', label: 'DD/MM/YYYY (UK/EU)' },
                      { value: 'YYYY-MM-DD', label: 'YYYY-MM-DD (ISO)' },
                    ]}
                    value={generalSettings.date_format}
                    onChange={(value) => setGeneralSettings({...generalSettings, date_format: value})}
                    placeholder="Select format"
                  />

                  <Select
                    label="Number Format"
                    options={[
                      { value: 'US', label: '1,234.56 (US)' },
                      { value: 'EU', label: '1.234,56 (EU)' },
                      { value: 'SI', label: '1 234,56 (SI)' },
                    ]}
                    value={generalSettings.number_format}
                    onChange={(value) => setGeneralSettings({...generalSettings, number_format: value})}
                    placeholder="Select format"
                  />
                </div>

                <div className="border-t border-border pt-6">
                  <h4 className="font-medium text-text-primary mb-4">Behavior</h4>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Auto Refresh</p>
                        <p className="text-sm text-text-muted">Automatically refresh data at intervals</p>
                      </div>
                      <Switch
                        checked={generalSettings.auto_refresh}
                        onChange={(checked) => setGeneralSettings({...generalSettings, auto_refresh: checked})}
                      />
                    </div>

                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div className="flex-1">
                        <p className="font-medium text-text-primary">Refresh Interval</p>
                        <p className="text-sm text-text-muted">Seconds between automatic refreshes</p>
                      </div>
                      <Input
                        type="number"
                        min="5"
                        max="300"
                        step="5"
                        value={generalSettings.refresh_interval}
                        onChange={(e) => setGeneralSettings({...generalSettings, refresh_interval: parseInt(e.target.value)})}
                        className="w-24"
                        disabled={!generalSettings.auto_refresh}
                      />
                    </div>

                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Confirm Actions</p>
                        <p className="text-sm text-text-muted">Show confirmation dialogs for destructive actions</p>
                      </div>
                      <Switch
                        checked={generalSettings.confirm_actions}
                        onChange={(checked) => setGeneralSettings({...generalSettings, confirm_actions: checked})}
                      />
                    </div>

                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Compact Mode</p>
                        <p className="text-sm text-text-muted">Reduce spacing for more content density</p>
                      </div>
                      <Switch
                        checked={generalSettings.compact_mode}
                        onChange={(checked) => setGeneralSettings({...generalSettings, compact_mode: checked})}
                      />
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>
          </>
        )}

        {/* Appearance Tab */}
        {activeTab === 'appearance' && (
          <>
            <Card variant="default">
              <CardHeader>
                <CardTitle>Theme & Appearance</CardTitle>
                <CardDescription>Customize the look and feel of the platform</CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                <div>
                  <label className="block text-sm font-medium text-text-secondary mb-3">Theme</label>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    {THEMES.map(theme => (
                      <button
                        key={theme.id}
                        onClick={() => setAppearanceSettings({...appearanceSettings, theme: theme.id})}
                        className={cn(
                          'relative p-4 rounded-xl border-2 transition-all text-left',
                          appearanceSettings.theme === theme.id
                            ? 'border-accent-purple bg-accent-purple/5'
                            : 'border-border hover:border-accent-purple/50'
                        )}
                      >
                        <div className="flex items-center gap-3">
                          <div className="w-10 h-10 rounded-lg bg-bg-tertiary flex items-center justify-center">
                            <theme.icon className="w-5 h-5 text-text-primary" />
                          </div>
                          <div>
                            <p className="font-medium text-text-primary">{theme.name}</p>
                            <p className="text-xs text-text-muted">{theme.description}</p>
                          </div>
                        </div>
                        {appearanceSettings.theme === theme.id && (
                          <div className="absolute top-2 right-2 w-5 h-5 rounded-full bg-accent-purple flex items-center justify-center">
                            <Check className="w-3 h-3 text-white" />
                          </div>
                        )}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="border-t border-border pt-6">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <Select
                      label="Chart Theme"
                      options={[
                        { value: 'dark', label: 'Dark' },
                        { value: 'light', label: 'Light' },
                        { value: 'auto', label: 'Auto (match app theme)' },
                      ]}
                      value={appearanceSettings.chart_theme}
                      onChange={(value) => setAppearanceSettings({...appearanceSettings, chart_theme: value})}
                      placeholder="Select chart theme"
                    />

                    <Select
                      label="UI Density"
                      options={[
                        { value: 'comfortable', label: 'Comfortable' },
                        { value: 'compact', label: 'Compact' },
                        { value: 'spacious', label: 'Spacious' },
                      ]}
                      value={appearanceSettings.density}
                      onChange={(value) => setAppearanceSettings({...appearanceSettings, density: value})}
                      placeholder="Select density"
                    />

                    <Select
                      label="Font Size"
                      options={[
                        { value: 'small', label: 'Small (13px)' },
                        { value: 'medium', label: 'Medium (14px)' },
                        { value: 'large', label: 'Large (16px)' },
                      ]}
                      value={appearanceSettings.font_size}
                      onChange={(value) => setAppearanceSettings({...appearanceSettings, font_size: value})}
                      placeholder="Select font size"
                    />

                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Animations</p>
                        <p className="text-sm text-text-muted">Enable UI transitions and animations</p>
                      </div>
                      <Switch
                        checked={appearanceSettings.animations}
                        onChange={(checked) => setAppearanceSettings({...appearanceSettings, animations: checked})}
                      />
                    </div>

                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Reduced Motion</p>
                        <p className="text-sm text-text-muted">Minimize motion for accessibility</p>
                      </div>
                      <Switch
                        checked={appearanceSettings.reduced_motion}
                        onChange={(checked) => setAppearanceSettings({...appearanceSettings, reduced_motion: checked})}
                      />
                    </div>

                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Collapse Sidebar</p>
                        <p className="text-sm text-text-muted">Start with sidebar collapsed</p>
                      </div>
                      <Switch
                        checked={appearanceSettings.sidebar_collapsed}
                        onChange={(checked) => setAppearanceSettings({...appearanceSettings, sidebar_collapsed: checked})}
                      />
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>
          </>
        )}

        {/* Notifications Tab */}
        {activeTab === 'notifications' && (
          <>
            <Card variant="default">
              <CardHeader>
                <CardTitle>Notification Preferences</CardTitle>
                <CardDescription>Choose what events trigger notifications</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {NOTIFICATION_TYPES.map((notif) => (
                    <div key={notif.key} className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">{notif.label}</p>
                        <p className="text-sm text-text-muted">{notif.description}</p>
                      </div>
                      <Switch
                        checked={notificationSettings[notif.key as keyof typeof notificationSettings]}
                        onChange={(checked) => setNotificationSettings({...notificationSettings, [notif.key]: checked})}
                      />
                    </div>
                  ))}
                </div>

                <div className="border-t border-border pt-6">
                  <h4 className="font-medium text-text-primary mb-4">Delivery Methods</h4>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Email Notifications</p>
                        <p className="text-sm text-text-muted">Receive notifications via email</p>
                      </div>
                      <Switch
                        checked={notificationSettings.email}
                        onChange={(checked) => setNotificationSettings({...notificationSettings, email: checked})}
                      />
                    </div>

                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Push Notifications</p>
                        <p className="text-sm text-text-muted">Browser push notifications (requires permission)</p>
                      </div>
                      <Switch
                        checked={notificationSettings.push}
                        onChange={(checked) => setNotificationSettings({...notificationSettings, push: checked})}
                      />
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>
          </>
        )}

        {/* Trading Tab */}
        {activeTab === 'trading' && (
          <>
            <Card variant="default">
              <CardHeader>
                <CardTitle>Trading Defaults</CardTitle>
                <CardDescription>Configure default order behavior and trading preferences</CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                  <Select
                    label="Default Order Type"
                    options={[
                      { value: 'market', label: 'Market' },
                      { value: 'limit', label: 'Limit' },
                      { value: 'stop', label: 'Stop' },
                      { value: 'stop_limit', label: 'Stop Limit' },
                    ]}
                    value={tradingSettings.default_order_type}
                    onChange={(value) => setTradingSettings({...tradingSettings, default_order_type: value})}
                    placeholder="Select order type"
                  />

                  <Select
                    label="Default Time in Force"
                    options={[
                      { value: 'day', label: 'Day' },
                      { value: 'gtc', label: 'Good Till Cancelled' },
                      { value: 'ioc', label: 'Immediate or Cancel' },
                      { value: 'fok', label: 'Fill or Kill' },
                    ]}
                    value={tradingSettings.default_time_in_force}
                    onChange={(value) => setTradingSettings({...tradingSettings, default_time_in_force: value})}
                    placeholder="Select TIF"
                  />

                  <Input
                    label="Default Quantity"
                    type="number"
                    min="1"
                    step="1"
                    value={tradingSettings.default_quantity}
                    onChange={(e) => setTradingSettings({...tradingSettings, default_quantity: parseInt(e.target.value)})}
                  />

                  <Input
                    label="Default Slippage (%)"
                    type="number"
                    min="0"
                    max="5"
                    step="0.01"
                    value={tradingSettings.default_slippage}
                    onChange={(e) => setTradingSettings({...tradingSettings, default_slippage: parseFloat(e.target.value)})}
                  />

                  <Input
                    label="Default Commission ($)"
                    type="number"
                    min="0"
                    step="0.01"
                    value={tradingSettings.default_commission}
                    onChange={(e) => setTradingSettings({...tradingSettings, default_commission: parseFloat(e.target.value)})}
                  />
                </div>

                <div className="border-t border-border pt-6">
                  <h4 className="font-medium text-text-primary mb-4">Behavior</h4>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Fractional Shares</p>
                        <p className="text-sm text-text-muted">Allow fractional share quantities</p>
                      </div>
                      <Switch
                        checked={tradingSettings.enable_fractional}
                        onChange={(checked) => setTradingSettings({...tradingSettings, enable_fractional: checked})}
                      />
                    </div>

                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Extended Hours</p>
                        <p className="text-sm text-text-muted">Show pre-market and after-hours data</p>
                      </div>
                      <Switch
                        checked={tradingSettings.show_extended_hours}
                        onChange={(checked) => setTradingSettings({...tradingSettings, show_extended_hours: checked})}
                      />
                    </div>

                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Confirm Orders</p>
                        <p className="text-sm text-text-muted">Require confirmation before placing orders</p>
                      </div>
                      <Switch
                        checked={tradingSettings.confirm_orders}
                        onChange={(checked) => setTradingSettings({...tradingSettings, confirm_orders: checked})}
                      />
                    </div>

                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Confirm Cancels</p>
                        <p className="text-sm text-text-muted">Require confirmation before cancelling orders</p>
                      </div>
                      <Switch
                        checked={tradingSettings.confirm_cancels}
                        onChange={(checked) => setTradingSettings({...tradingSettings, confirm_cancels: checked})}
                      />
                    </div>

                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Quick Trade</p>
                        <p className="text-sm text-text-muted">Enable one-click quick trade panel</p>
                      </div>
                      <Switch
                        checked={tradingSettings.quick_trade_enabled}
                        onChange={(checked) => setTradingSettings({...tradingSettings, quick_trade_enabled: checked})}
                      />
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>
          </>
        )}

        {/* Risk Limits Tab */}
        {activeTab === 'risk' && (
          <>
            <Card variant="default">
              <CardHeader>
                <CardTitle>Risk Limits</CardTitle>
                <CardDescription>Configure risk management limits for paper trading accounts</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <Table
                  columns={[
                    { key: 'label', header: 'Limit', accessor: (r) => (
                      <div>
                        <p className="font-medium text-text-primary">{r.label}</p>
                        <p className="text-xs text-text-muted">Default: {r.default}{r.type === 'percentage' ? '%' : r.type === 'number' ? 'x' : ''}</p>
                      </div>
                    ), width: '40%' },
                    { key: 'value', header: 'Value', accessor: (r) => (
                      <Input
                        type="number"
                        min={r.min}
                        max={r.max}
                        step={r.step || (r.type === 'integer' ? 1 : r.type === 'percentage' ? 1 : 0.1)}
                        value={r.value}
                        onChange={(e) => setRiskSettings(riskSettings.map(l => l.key === r.key ? {...l, value: r.type === 'integer' ? parseInt(e.target.value) : parseFloat(e.target.value)} : l))}
                        className="w-32"
                      />
                    ), width: '15%' },
                    { key: 'type', header: 'Type', accessor: (r) => <Badge variant="neutral" size="sm">{r.type}</Badge>, width: '10%' },
                    { key: 'range', header: 'Range', accessor: (r) => <span className="text-sm text-text-muted font-mono">{r.min} – {r.max}{r.type === 'percentage' ? '%' : r.type === 'number' ? 'x' : ''}</span>, width: '15%' },
                    { key: 'actions', header: '', accessor: (r) => (
                      <Button variant="ghost" size="icon" onClick={() => setRiskSettings(riskSettings.map(l => l.key === r.key ? {...l, value: l.default} : l))} aria-label="Reset to default">
                        <RotateCcw className="w-4 h-4" />
                      </Button>
                    ), width: '10%', align: 'right' },
                  ]}
                  data={riskSettings}
                  keyExtractor={(r) => r.key}
                  striped
                  hoverable
                  compact
                />
              </CardContent>
            </Card>
          </>
        )}

        {/* API & Keys Tab */}
        {activeTab === 'api' && (
          <>
            <Card variant="default">
              <CardHeader>
                <CardTitle>API Endpoints</CardTitle>
                <CardDescription>Configure backend API connections</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <Table
                  columns={[
                    { key: 'name', header: 'Environment', accessor: (e) => <span className="font-medium text-text-primary">{e.name}</span>, width: '20%' },
                    { key: 'url', header: 'URL', accessor: (e) => <span className="font-mono text-sm text-text-secondary">{e.url}</span>, width: '35%' },
                    { key: 'status', header: 'Status', accessor: (e) => (
                      <Badge variant={e.status === 'connected' ? 'success' : 'neutral'} size="sm">
                        {e.status === 'connected' ? <Check className="w-3 h-3 mr-1" /> : <AlertTriangle className="w-3 h-3 mr-1" />}
                        {e.status === 'connected' ? 'Connected' : 'Disconnected'}
                      </Badge>
                    ), width: '20%' },
                    { key: 'actions', header: '', accessor: () => (
                      <div className="flex items-center justify-end gap-1">
                        <Button variant="ghost" size="icon" aria-label="Set as active">
                          <ExternalLink className="w-4 h-4" />
                        </Button>
                        <Button variant="ghost" size="icon" className="text-accent-red hover:text-accent-red" aria-label="Remove endpoint">
                          <Trash2 className="w-4 h-4" />
                        </Button>
                      </div>
                    ), width: '25%', align: 'right' },
                  ]}
                  data={apiSettings.endpoints}
                  keyExtractor={(e) => e.name}
                  striped
                  hoverable
                />

                <div className="border-t border-border pt-6">
                  <Button variant="outline" onClick={() => setApiSettings({...apiSettings, endpoints: [...apiSettings.endpoints, { name: 'Custom', url: '', status: 'disconnected' }]})}>
                    <Plus className="w-4 h-4 mr-1" />
                    Add Endpoint
                  </Button>
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardHeader>
                <CardTitle>API Credentials</CardTitle>
                <CardDescription>Authentication keys for API access</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                  <div className="relative">
                    <Input
                      label="API Key"
                      type={apiSettings.api_key ? 'password' : 'text'}
                      value={apiSettings.api_key}
                      onChange={(e) => setApiSettings({...apiSettings, api_key: e.target.value})}
                      placeholder="Enter API key"
                    />
                    <button
                      type="button"
                      className="absolute right-3 top-[38px] text-text-muted hover:text-text-primary"
                      onClick={() => setApiSettings({...apiSettings, api_key: apiSettings.api_key})}
                    >
                      {apiSettings.api_key ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                    </button>
                  </div>

                  <div className="relative">
                    <Input
                      label="API Secret"
                      type="password"
                      value={apiSettings.api_secret}
                      onChange={(e) => setApiSettings({...apiSettings, api_secret: e.target.value})}
                      placeholder="Enter API secret"
                    />
                    <button
                      type="button"
                      className="absolute right-3 top-[38px] text-text-muted hover:text-text-primary"
                    >
                      <EyeOff className="w-5 h-5" />
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                  <Input
                    label="Request Timeout (ms)"
                    type="number"
                    min="5000"
                    max="120000"
                    step="1000"
                    value={apiSettings.timeout}
                    onChange={(e) => setApiSettings({...apiSettings, timeout: parseInt(e.target.value)})}
                  />

                  <Input
                    label="Retry Attempts"
                    type="number"
                    min="0"
                    max="10"
                    step="1"
                    value={apiSettings.retry_attempts}
                    onChange={(e) => setApiSettings({...apiSettings, retry_attempts: parseInt(e.target.value)})}
                  />

                  <Input
                    label="Rate Limit Buffer"
                    type="number"
                    min="0.5"
                    max="1"
                    step="0.05"
                    value={apiSettings.rate_limit_buffer}
                    onChange={(e) => setApiSettings({...apiSettings, rate_limit_buffer: parseFloat(e.target.value)})}
                  />
                </div>
              </CardContent>
            </Card>
          </>
        )}

        {/* Data & Storage Tab */}
        {activeTab === 'data' && (
          <>
            <Card variant="default">
              <CardHeader>
                <CardTitle>Data & Cache Settings</CardTitle>
                <CardDescription>Configure data retention, caching, and storage</CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                  <Input
                    label="Cache Duration (minutes)"
                    type="number"
                    min="1"
                    max="60"
                    step="1"
                    value={dataSettings.cache_duration}
                    onChange={(e) => setDataSettings({...dataSettings, cache_duration: parseInt(e.target.value)})}
                  />

                  <Input
                    label="Max Candle History"
                    type="number"
                    min="100"
                    max="50000"
                    step="100"
                    value={dataSettings.max_candle_history}
                    onChange={(e) => setDataSettings({...dataSettings, max_candle_history: parseInt(e.target.value)})}
                  />

                  <Input
                    label="Data Retention (days)"
                    type="number"
                    min="30"
                    max="2555"
                    step="1"
                    value={dataSettings.data_retention_days}
                    onChange={(e) => setDataSettings({...dataSettings, data_retention_days: parseInt(e.target.value)})}
                  />
                </div>

                <div className="border-t border-border pt-6">
                  <h4 className="font-medium text-text-primary mb-4">Export & Storage</h4>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Auto Export</p>
                        <p className="text-sm text-text-muted">Automatically export data on schedule</p>
                      </div>
                      <Switch
                        checked={dataSettings.auto_export}
                        onChange={(checked) => setDataSettings({...dataSettings, auto_export: checked})}
                      />
                    </div>

                    <div className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">Compress Storage</p>
                        <p className="text-sm text-text-muted">Compress local storage to save space</p>
                      </div>
                      <Switch
                        checked={dataSettings.compress_storage}
                        onChange={(checked) => setDataSettings({...dataSettings, compress_storage: checked})}
                      />
                    </div>
                  </div>

                  <Select
                    label="Export Format"
                    options={[
                      { value: 'csv', label: 'CSV' },
                      { value: 'json', label: 'JSON' },
                      { value: 'parquet', label: 'Parquet' },
                    ]}
                    value={dataSettings.export_format}
                    onChange={(value) => setDataSettings({...dataSettings, export_format: value})}
                    placeholder="Select format"
                  />
                </div>

                <div className="border-t border-border pt-6">
                  <h4 className="font-medium text-text-primary mb-4">Data Management</h4>
                  <div className="flex flex-wrap gap-2">
                    <Button variant="outline" onClick={() => {}}>
                      <Download className="w-4 h-4 mr-1" />
                      Export All Data
                    </Button>
                    <Button variant="outline" onClick={() => {}}>
                      <Upload className="w-4 h-4 mr-1" />
                      Import Data
                    </Button>
                    <Button variant="outline" className="text-accent-red hover:text-accent-red border-accent-red/50" onClick={() => {}}>
                      <Trash2 className="w-4 h-4 mr-1" />
                      Clear Cache
                    </Button>
                    <Button variant="outline" className="text-accent-red hover:text-accent-red border-accent-red/50" onClick={() => {}}>
                      <Database className="w-4 h-4 mr-1" />
                      Reset Database
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>
          </>
        )}

        {/* Advanced Tab */}
        {activeTab === 'advanced' && (
          <>
            <Card variant="default">
              <CardHeader>
                <CardTitle>Advanced Settings</CardTitle>
                <CardDescription>Developer and experimental options</CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                <div className="p-4 bg-accent-yellow/5 border border-accent-yellow/20 rounded-lg">
                  <div className="flex items-start gap-3">
                    <AlertTriangle className="w-5 h-5 text-accent-yellow flex-shrink-0 mt-0.5" />
                    <div>
                      <p className="font-medium text-text-primary">Advanced Settings</p>
                      <p className="text-sm text-text-muted mt-1">These settings affect platform behavior. Only modify if you understand the implications.</p>
                    </div>
                  </div>
                </div>

                <div className="space-y-4">
                  {[
                    { key: 'debug_mode', label: 'Debug Mode', description: 'Enable verbose logging and debug panels', default: false },
                    { key: 'experimental_features', label: 'Experimental Features', description: 'Enable features under development', default: false },
                    { key: 'telemetry', label: 'Telemetry', description: 'Send anonymous usage data to improve the platform', default: true },
                    { key: 'auto_update', label: 'Auto Update', description: 'Automatically check for and apply updates', default: true },
                    { key: 'dev_tools', label: 'Developer Tools', description: 'Show developer tools in the sidebar', default: false },
                    { key: 'strict_mode', label: 'Strict Mode', description: 'Enforce stricter validation and error handling', default: false },
                  ].map(setting => (
                    <div key={setting.key} className="flex items-center justify-between p-4 bg-bg-tertiary/50 rounded-lg">
                      <div>
                        <p className="font-medium text-text-primary">{setting.label}</p>
                        <p className="text-sm text-text-muted">{setting.description}</p>
                      </div>
                      <Switch
                        checked={false}
                        onChange={() => {}}
                      />
                    </div>
                  ))}
                </div>

                <div className="border-t border-border pt-6">
                  <h4 className="font-medium text-text-primary mb-4">System Information</h4>
                  <Table
                    columns={[
                      { key: 'key', header: 'Property', accessor: (r) => <span className="font-mono text-sm text-text-secondary">{r.key}</span>, width: '40%' },
                      { key: 'value', header: 'Value', accessor: (r) => <span className="font-mono text-sm text-text-primary">{r.value}</span>, width: '60%' },
                    ]}
                    data={[
                      { key: 'Version', value: '1.0.0' },
                      { key: 'Build', value: '2024.12.31' },
                      { key: 'React', value: '18.2.0' },
                      { key: 'TypeScript', value: '5.3.3' },
                      { key: 'Vite', value: '5.0.0' },
                      { key: 'Tailwind', value: '3.4.0' },
                      { key: 'Backend API', value: 'v1.0.0' },
                      { key: 'Node', value: '20.10.0' },
                    ]}
                    keyExtractor={(r) => r.key}
                    striped
                    hoverable
                    compact
                  />
                </div>
              </CardContent>
            </Card>
          </>
        )}
      </div>
    </div>
  );
}

// Missing imports
