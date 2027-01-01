/** Predictions Page */

import { useState } from 'react';
import { useAccounts } from '@api/hooks';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@components/ui/Card';
import { Button } from '@components/ui/Button';
import { Select } from '@components/ui/Select';
import { Table } from '@components/ui/Table';
import { Badge } from '@components/ui/Badge';
import { formatCurrency, formatPercentage } from '@api/client';
import {
  TrendingUp,
  TrendingDown,
  RefreshCw,
  Brain,
  Zap,
  Target,
  BarChart2,
  CheckCircle,
  XCircle
} from 'lucide-react';
import { cn } from '@utils/cn';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Area } from 'recharts';

// Mock ML models
const ML_MODELS = [
  { id: 'lstm_v1', name: 'LSTM v1.2', type: 'Deep Learning', description: 'Long Short-Term Memory network for sequence prediction', accuracy: 0.673, sharpe: 1.42 },
  { id: 'transformer_v1', name: 'Transformer v1.0', type: 'Attention', description: 'Transformer architecture with multi-head attention', accuracy: 0.691, sharpe: 1.58 },
  { id: 'xgboost_v2', name: 'XGBoost v2.1', type: 'Gradient Boosting', description: 'Extreme Gradient Boosting with feature engineering', accuracy: 0.658, sharpe: 1.35 },
  { id: 'ensemble_v1', name: 'Ensemble v1.0', type: 'Ensemble', description: 'Weighted ensemble of all models', accuracy: 0.712, sharpe: 1.72 },
];

// Mock predictions data
const generateMockPredictions = (_symbol: string, _modelId: string, horizon: number) => {
  const predictions = [];
  const basePrice = 150 + Math.random() * 200;

  for (let i = 1; i <= horizon; i++) {
    const date = new Date();
    date.setDate(date.getDate() + i);

    // Generate prediction with some noise
    const drift = (Math.random() - 0.48) * 0.02; // Slight upward bias
    const volatility = 0.015;
    const noise = (Math.random() - 0.5) * volatility;

    const predictedPrice = basePrice * Math.exp(drift + noise);
    const lowerBound = predictedPrice * 0.95;
    const upperBound = predictedPrice * 1.05;
    const confidence = Math.max(0.5, 0.9 - i * 0.02); // Confidence decreases with horizon

    predictions.push({
      date: date.toISOString().split('T')[0],
      predicted: predictedPrice.toFixed(2),
      lower: lowerBound.toFixed(2),
      upper: upperBound.toFixed(2),
      confidence: (confidence * 100).toFixed(1),
      direction: predictedPrice > basePrice ? 'up' : 'down',
      magnitude: Math.abs(predictedPrice - basePrice) / basePrice,
    });
  }

  return predictions;
};

// Mock historical predictions for backtesting
const generateHistoricalPredictions = (_symbol: string, _modelId: string, days: number) => {
  const data = [];
  let actualPrice = 150 + Math.random() * 200;

  for (let i = days; i >= 0; i--) {
    const date = new Date();
    date.setDate(date.getDate() - i);

    const actualChange = (Math.random() - 0.5) * 0.03;
    const predictedChange = actualChange + (Math.random() - 0.5) * 0.015; // Some prediction error

    actualPrice = Math.max(1, actualPrice * (1 + actualChange));
    const predictedPrice = actualPrice * (1 + predictedChange - actualChange);

    data.push({
      date: date.toISOString().split('T')[0],
      actual: actualPrice.toFixed(2),
      predicted: predictedPrice.toFixed(2),
      directionActual: actualChange >= 0 ? 'up' : 'down',
      directionPredicted: predictedChange >= 0 ? 'up' : 'down',
      correct: (actualChange >= 0) === (predictedChange >= 0),
    });
  }

  return data;
};

export function Predictions() {
  const [selectedSymbol, setSelectedSymbol] = useState<string>('AAPL');
  const [selectedModel, setSelectedModel] = useState<string>('ensemble_v1');
  const [predictionHorizon, setPredictionHorizon] = useState<number>(10);
  const [showHistorical, setShowHistorical] = useState(false);
  const [activeTab, setActiveTab] = useState<'forecast' | 'performance' | 'models'>('forecast');

  useAccounts(true); // Keep for future use

  const model = ML_MODELS.find(m => m.id === selectedModel) || ML_MODELS[0];
  const forecastPredictions = generateMockPredictions(selectedSymbol, selectedModel, predictionHorizon);
  const historicalPredictions = generateHistoricalPredictions(selectedSymbol, selectedModel, 60);

  // Calculate performance metrics
  const correctPredictions = historicalPredictions.filter(p => p.correct).length;
  const totalPredictions = historicalPredictions.length;
  const accuracy = (correctPredictions / totalPredictions * 100).toFixed(1);
  const upAccuracy = historicalPredictions.filter(p => p.directionActual === 'up' && p.correct).length /
    Math.max(1, historicalPredictions.filter(p => p.directionActual === 'up').length) * 100;
  const downAccuracy = historicalPredictions.filter(p => p.directionActual === 'down' && p.correct).length /
    Math.max(1, historicalPredictions.filter(p => p.directionActual === 'down').length) * 100;

  // Current price for chart (use a reasonable default since we don't fetch live quote here)
  const currentPrice = 150;

  // Chart data combining actual and predicted
  const chartData = [
    ...historicalPredictions.slice(-30).map(p => ({
      date: p.date,
      actual: parseFloat(p.actual),
      predicted: parseFloat(p.predicted),
      type: 'historical'
    })),
    ...forecastPredictions.map(p => ({
      date: p.date,
      actual: null,
      predicted: parseFloat(p.predicted),
      lower: parseFloat(p.lower),
      upper: parseFloat(p.upper),
      type: 'forecast'
    }))
  ];

  const handleSymbolChange = (value: string) => {
    setSelectedSymbol(value);
  };

  const handleModelChange = (value: string) => {
    setSelectedModel(value);
  };

  // Available symbols
  const availableSymbols = ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META', 'TSLA', 'NVDA', 'JPM', 'V', 'JNJ'];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-accent-purple/10 flex items-center justify-center">
            <Brain className="w-5 h-5 text-accent-purple" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-text-primary">ML Predictions</h1>
            <p className="text-text-muted mt-1">Machine learning forecasts and model performance</p>
          </div>
        </div>
        <Button variant="outline" onClick={() => window.location.reload()}>
          <RefreshCw className="w-4 h-4 mr-1" aria-hidden="true" />
          Refresh
        </Button>
      </div>

      {/* Controls Row */}
      <Card variant="default">
        <CardContent className="p-4">
          <div className="flex flex-wrap items-end gap-4">
            <div className="flex-1 min-w-[200px]">
              <label className="block text-sm font-medium text-text-secondary mb-1">Symbol</label>
              <Select
                options={availableSymbols.map(s => ({ value: s, label: s }))}
                value={selectedSymbol}
                onChange={handleSymbolChange}
                placeholder="Select symbol"
              />
            </div>

            <div className="flex-1 min-w-[200px]">
              <label className="block text-sm font-medium text-text-secondary mb-1">Model</label>
              <Select
                options={ML_MODELS.map(m => ({ value: m.id, label: m.name }))}
                value={selectedModel}
                onChange={handleModelChange}
                placeholder="Select model"
              />
            </div>

            <div className="min-w-[150px]">
              <label className="block text-sm font-medium text-text-secondary mb-1">Horizon (days)</label>
              <Select
                options={[
                  { value: '5', label: '5 days' },
                  { value: '10', label: '10 days' },
                  { value: '20', label: '20 days' },
                  { value: '30', label: '30 days' },
                ]}
                value={predictionHorizon.toString()}
                onChange={(value: string) => setPredictionHorizon(parseInt(value))}
                placeholder="Select horizon"
              />
            </div>

            <div className="flex items-center gap-2">
              <label className="flex items-center gap-2 text-sm text-text-secondary cursor-pointer">
                <input
                  type="checkbox"
                  checked={showHistorical}
                  onChange={(e) => setShowHistorical(e.target.checked)}
                  className="rounded border-border-accent"
                />
                Show Historical
              </label>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Model Info Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Model Accuracy</p>
                <p className="text-2xl font-bold text-text-primary">{(model.accuracy * 100).toFixed(1)}%</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-blue/10 flex items-center justify-center">
                <Target className="w-5 h-5 text-accent-blue" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Sharpe Ratio</p>
                <p className="text-2xl font-bold text-text-primary">{model.sharpe.toFixed(2)}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-green/10 flex items-center justify-center">
                <TrendingUp className="w-5 h-5 text-accent-green" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Type</p>
                <p className="text-lg font-medium text-text-primary">{model.type}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-purple/10 flex items-center justify-center">
                <Brain className="w-5 h-5 text-accent-purple" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardContent className="py-4">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-text-muted">Current Price</p>
                <p className="text-2xl font-bold text-text-primary">{formatCurrency(currentPrice.toFixed(2))}</p>
              </div>
              <div className="w-10 h-10 rounded-xl bg-accent-yellow/10 flex items-center justify-center">
                <Zap className="w-5 h-5 text-accent-yellow" aria-hidden="true" />
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 bg-bg-tertiary rounded-lg p-1" role="tablist">
        <button
          role="tab"
          aria-selected={activeTab === 'forecast'}
          onClick={() => setActiveTab('forecast')}
          className={cn(
            'px-4 py-2 rounded-md text-sm font-medium transition-colors',
            activeTab === 'forecast'
              ? 'bg-bg-primary text-text-primary shadow-sm'
              : 'text-text-muted hover:text-text-primary'
          )}
        >
          Forecast
        </button>
        <button
          role="tab"
          aria-selected={activeTab === 'performance'}
          onClick={() => setActiveTab('performance')}
          className={cn(
            'px-4 py-2 rounded-md text-sm font-medium transition-colors',
            activeTab === 'performance'
              ? 'bg-bg-primary text-text-primary shadow-sm'
              : 'text-text-muted hover:text-text-primary'
          )}
        >
          Performance
        </button>
        <button
          role="tab"
          aria-selected={activeTab === 'models'}
          onClick={() => setActiveTab('models')}
          className={cn(
            'px-4 py-2 rounded-md text-sm font-medium transition-colors',
            activeTab === 'models'
              ? 'bg-bg-primary text-text-primary shadow-sm'
              : 'text-text-muted hover:text-text-primary'
          )}
        >
          Models
        </button>
      </div>

      {/* Tab Content */}
      {activeTab === 'forecast' && (
        <div className="space-y-6">
          {/* Prediction Chart */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>{selectedSymbol} - {model.name} Forecast ({predictionHorizon} Days)</CardTitle>
              <CardDescription>Shaded area shows 90% confidence interval</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="h-[400px]">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tick={{ fill: '#888', fontSize: 11 }}
                      tickFormatter={(value: string) => new Date(value).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) as string}
                      interval="preserveStartEnd"
                    />
                    <YAxis
                      tick={{ fill: '#888', fontSize: 11 }}
                      tickFormatter={(value) => '$' + value.toFixed(0)}
                      width={60}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#1a1a1a',
                        border: '1px solid #333',
                        borderRadius: '8px',
                        boxShadow: '0 4px 12px rgba(0,0,0,0.3)',
                      }}
                      labelFormatter={(value: any) => value ? new Date(value).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' }) : ''}
                      formatter={(value: any, name: any) => [value ? '$' + value.toFixed(2) : 'N/A', name]}
                    />

                    {/* Confidence interval area for forecast */}
                    <Area
                      type="monotone"
                      dataKey="upper"
                      data={chartData.filter(d => d.type === 'forecast') as any}
                      stroke="transparent"
                      fill="#3b82f6"
                      fillOpacity={0.1}
                    />
                    <Area
                      type="monotone"
                      dataKey="lower"
                      data={chartData.filter(d => d.type === 'forecast') as any}
                      stroke="transparent"
                      fill="#3b82f6"
                      fillOpacity={0.1}
                    />

                    {/* Actual price line (historical) */}
                    <Line
                      type="monotone"
                      dataKey="actual"
                      data={chartData.filter(d => d.type === 'historical')}
                      stroke="#10b981"
                      strokeWidth={2}
                      dot={false}
                      name="Actual"
                    />

                    {/* Predicted price line (historical) */}
                    <Line
                      type="monotone"
                      dataKey="predicted"
                      data={chartData.filter(d => d.type === 'historical')}
                      stroke="#f59e0b"
                      strokeWidth={2}
                      strokeDasharray="5 5"
                      dot={false}
                      name="Predicted (Historical)"
                    />

                    {/* Forecast line */}
                    <Line
                      type="monotone"
                      dataKey="predicted"
                      data={chartData.filter(d => d.type === 'forecast')}
                      stroke="#3b82f6"
                      strokeWidth={2.5}
                      dot={false}
                      name="Forecast"
                    />

                    {/* Current price reference line */}
                    <Line
                      type="monotone"
                      dataKey="actual"
                      data={[
                        { date: chartData[0]?.date, actual: currentPrice },
                        { date: chartData[chartData.length - 1]?.date, actual: currentPrice }
                      ]}
                      stroke="#666"
                      strokeWidth={1}
                      strokeDasharray="2 4"
                      dot={false}
                      name="Current"
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Forecast Table */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Forecast Details</CardTitle>
            </CardHeader>
            <CardContent>
              <Table
                columns={[
                  { key: 'date', header: 'Date', accessor: (r) => r.date, width: '120px' },
                  { key: 'predicted', header: 'Predicted', accessor: (r) => formatCurrency(r.predicted), align: 'right', width: '120px' },
                  { key: 'lower', header: 'Lower (5%)', accessor: (r) => formatCurrency(r.lower), align: 'right', width: '120px' },
                  { key: 'upper', header: 'Upper (95%)', accessor: (r) => formatCurrency(r.upper), align: 'right', width: '120px' },
                  { key: 'confidence', header: 'Confidence', accessor: (r) => (
                    <div className="flex items-center gap-2">
                      <div className="w-24 h-2 bg-bg-tertiary rounded-full overflow-hidden">
                        <div
                          className="h-full bg-accent-blue rounded-full transition-all"
                          style={{ width: r.confidence + '%' }}
                        />
                      </div>
                      <span className="text-sm font-mono text-text-secondary">{r.confidence}%</span>
                    </div>
                  ), width: '160px' },
                  { key: 'direction', header: 'Direction', accessor: (r) => (
                    <Badge variant={r.direction === 'up' ? 'success' : 'danger'} size="sm">
                      {r.direction === 'up' ? <TrendingUp className="w-3 h-3 mr-1" /> : <TrendingDown className="w-3 h-3 mr-1" />}
                      {r.direction === 'up' ? 'Bullish' : 'Bearish'}
                    </Badge>
                  ), align: 'center', width: '100px' },
                  { key: 'magnitude', header: 'Magnitude', accessor: (r) => formatPercentage(r.magnitude.toString(), 2), align: 'right', width: '100px' },
                ]}
                data={forecastPredictions}
                keyExtractor={(r) => r.date}
                striped
                hoverable
                compact
              />
            </CardContent>
          </Card>
        </div>
      )}

      {activeTab === 'performance' && (
        <div className="space-y-6">
          {/* Performance Metrics */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <Card variant="default">
              <CardContent className="py-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-text-muted">Overall Accuracy</p>
                    <p className="text-3xl font-bold text-accent-green">{accuracy}%</p>
                  </div>
                  <CheckCircle className="w-8 h-8 text-accent-green" aria-hidden="true" />
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardContent className="py-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-text-muted">Bullish Accuracy</p>
                    <p className="text-3xl font-bold text-accent-blue">{upAccuracy.toFixed(1)}%</p>
                  </div>
                  <TrendingUp className="w-8 h-8 text-accent-blue" aria-hidden="true" />
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardContent className="py-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-text-muted">Bearish Accuracy</p>
                    <p className="text-3xl font-bold text-accent-orange">{downAccuracy.toFixed(1)}%</p>
                  </div>
                  <TrendingDown className="w-8 h-8 text-accent-orange" aria-hidden="true" />
                </div>
              </CardContent>
            </Card>

            <Card variant="default">
              <CardContent className="py-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm text-text-muted">Total Predictions</p>
                    <p className="text-3xl font-bold text-text-primary">{totalPredictions}</p>
                  </div>
                  <BarChart2 className="w-8 h-8 text-text-muted" aria-hidden="true" />
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Performance Chart */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Historical Prediction vs Actual</CardTitle>
              <CardDescription>Last 60 days of model predictions compared to actual prices</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="h-[400px]">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={historicalPredictions.slice(-60)} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#2a2a2a" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tick={{ fill: '#888', fontSize: 11 }}
                      tickFormatter={(value: string) => new Date(value).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) as string}
                      interval="preserveStartEnd"
                    />
                    <YAxis
                      tick={{ fill: '#888', fontSize: 11 }}
                      tickFormatter={(value) => '$' + value.toFixed(0)}
                      width={60}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#1a1a1a',
                        border: '1px solid #333',
                        borderRadius: '8px',
                      }}
                      labelFormatter={(value: any) => value ? new Date(value).toLocaleDateString() : ''}
                      formatter={(value: any, name: any) => [value ? '$' + value.toFixed(2) : 'N/A', name]}
                    />

                    <Line
                      type="monotone"
                      dataKey="actual"
                      stroke="#10b981"
                      strokeWidth={2}
                      dot={false}
                      name="Actual"
                    />
                    <Line
                      type="monotone"
                      dataKey="predicted"
                      stroke="#f59e0b"
                      strokeWidth={2}
                      strokeDasharray="5 5"
                      dot={false}
                      name="Predicted"
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Historical Predictions Table */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Recent Predictions</CardTitle>
            </CardHeader>
            <CardContent>
              <Table
                columns={[
                  { key: 'date', header: 'Date', accessor: (r) => r.date, width: '120px' },
                  { key: 'actual', header: 'Actual', accessor: (r) => formatCurrency(r.actual), align: 'right', width: '120px' },
                  { key: 'predicted', header: 'Predicted', accessor: (r) => formatCurrency(r.predicted), align: 'right', width: '120px' },
                  { key: 'error', header: 'Error', accessor: (r) => {
                    const error = ((parseFloat(r.predicted) - parseFloat(r.actual)) / parseFloat(r.actual) * 100).toFixed(2);
                    return <span className={cn('font-mono', parseFloat(error) >= 0 ? 'text-accent-red' : 'text-accent-green')}>{parseFloat(error) >= 0 ? '+' : ''}{error}%</span>;
                  }, align: 'right', width: '100px' },
                  { key: 'directionActual', header: 'Actual Dir.', accessor: (r) => (
                    <Badge variant={r.directionActual === 'up' ? 'success' : 'danger'} size="sm">
                      {r.directionActual === 'up' ? '▲' : '▼'}
                    </Badge>
                  ), align: 'center', width: '100px' },
                  { key: 'directionPredicted', header: 'Pred. Dir.', accessor: (r) => (
                    <Badge variant={r.directionPredicted === 'up' ? 'success' : 'danger'} size="sm">
                      {r.directionPredicted === 'up' ? '▲' : '▼'}
                    </Badge>
                  ), align: 'center', width: '100px' },
                  { key: 'correct', header: 'Correct', accessor: (r) => r.correct ? (
                    <span className="flex items-center justify-center text-accent-green"><CheckCircle className="w-5 h-5" /></span>
                  ) : (
                    <span className="flex items-center justify-center text-accent-red"><XCircle className="w-5 h-5" /></span>
                  ), align: 'center', width: '80px' },
                ]}
                data={historicalPredictions.slice(-30).reverse()}
                keyExtractor={(r) => r.date}
                striped
                hoverable
                compact
              />
            </CardContent>
          </Card>
        </div>
      )}

      {activeTab === 'models' && (
        <div className="space-y-6">
          {/* Model Comparison */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>Model Comparison</CardTitle>
              <CardDescription>Compare performance across all available models</CardDescription>
            </CardHeader>
            <CardContent>
              <Table
                columns={[
                  { key: 'name', header: 'Model', accessor: (r) => (
                    <div>
                      <p className="font-medium text-text-primary">{r.name}</p>
                      <p className="text-sm text-text-muted">{r.type}</p>
                    </div>
                  ), width: '200px' },
                  { key: 'description', header: 'Description', accessor: (r) => (
                    <p className="text-sm text-text-secondary max-w-xs truncate">{r.description}</p>
                  ), width: '300px' },
                  { key: 'accuracy', header: 'Accuracy', accessor: (r) => (
                    <div className="flex items-center gap-2">
                      <div className="w-32 h-2 bg-bg-tertiary rounded-full overflow-hidden">
                        <div
                          className="h-full bg-accent-blue rounded-full transition-all"
                          style={{ width: (r.accuracy * 100) + '%' }}
                        />
                      </div>
                      <span className="font-mono font-medium text-text-primary">{(r.accuracy * 100).toFixed(1)}%</span>
                    </div>
                  ), align: 'center', width: '180px' },
                  { key: 'sharpe', header: 'Sharpe Ratio', accessor: (r) => (
                    <span className={cn('font-mono font-medium', r.sharpe > 1.5 ? 'text-accent-green' : r.sharpe > 1 ? 'text-accent-yellow' : 'text-accent-red')}>
                      {r.sharpe.toFixed(2)}
                    </span>
                  ), align: 'center', width: '140px' },
                  { key: 'actions', header: '', accessor: (r) => (
                    <Button
                      variant={selectedModel === r.id ? 'primary' : 'outline'}
                      size="sm"
                      onClick={() => handleModelChange(r.id)}
                    >
                      {selectedModel === r.id ? 'Active' : 'Select'}
                    </Button>
                  ), align: 'center', width: '100px' },
                ]}
                data={ML_MODELS}
                keyExtractor={(r) => r.id}
                striped
                hoverable
              />
            </CardContent>
          </Card>

          {/* Model Details */}
          <Card variant="default">
            <CardHeader>
              <CardTitle>{model.name} Details</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <div className="p-4 bg-bg-tertiary rounded-lg">
                  <p className="text-sm text-text-muted">Architecture</p>
                  <p className="text-lg font-medium text-text-primary">{model.type}</p>
                </div>
                <div className="p-4 bg-bg-tertiary rounded-lg">
                  <p className="text-sm text-text-muted">Accuracy</p>
                  <p className="text-lg font-medium text-text-primary">{(model.accuracy * 100).toFixed(1)}%</p>
                </div>
                <div className="p-4 bg-bg-tertiary rounded-lg">
                  <p className="text-sm text-text-muted">Sharpe Ratio</p>
                  <p className="text-lg font-medium text-text-primary">{model.sharpe.toFixed(2)}</p>
                </div>
                <div className="p-4 bg-bg-tertiary rounded-lg">
                  <p className="text-sm text-text-muted">Status</p>
                  <Badge variant="success" size="md">Production Ready</Badge>
                </div>
              </div>

              <div className="pt-4 border-t border-border">
                <h4 className="font-medium text-text-primary mb-3">Description</h4>
                <p className="text-text-secondary">{model.description}</p>
              </div>

              <div className="pt-4 border-t border-border">
                <h4 className="font-medium text-text-primary mb-3">Training Features</h4>
                <div className="flex flex-wrap gap-2">
                  {['Price Returns', 'Volume', 'Technical Indicators', 'Order Flow', 'Market Regime', 'Cross-Asset Correlations'].map(f => (
                    <Badge key={f} variant="neutral" size="sm">{f}</Badge>
                  ))}
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}