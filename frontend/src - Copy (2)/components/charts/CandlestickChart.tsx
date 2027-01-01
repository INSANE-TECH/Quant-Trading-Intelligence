/** Candlestick Chart Component using Lightweight Charts */

import { useEffect, useRef, useMemo } from 'react';
import { createChart, type IChartApi, type ISeriesApi, type Time, type ColorType, CandlestickSeries, HistogramSeries } from 'lightweight-charts';
import { cn } from '../../utils/cn';

interface CandlestickData {
  time: Time;
  open: number;
  high: number;
  low: number;
  close: number;
}

interface VolumeData {
  time: Time;
  value: number;
  color: string;
}

interface CandlestickChartProps {
  data: CandlestickData[];
  volumeData?: VolumeData[];
  // currentQuote removed - historical candlesticks must show pure Yahoo Finance OHLC
  // Paper trading quotes are displayed separately in the UI
  symbol?: string;
  height?: number;
  className?: string;
  onTimeframeChange?: (timeframe: string) => void;
  timeframe?: string;
  loading?: boolean;
  error?: string | null;
}

export function CandlestickChart({
  data,
  volumeData,
  // currentQuote removed - historical candlesticks show pure Yahoo Finance OHLC only
  symbol,
  height = 400,
  className,
  onTimeframeChange,
  timeframe = '1D',
  loading = false,
  error = null,
}: CandlestickChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null);
  const timeframeButtonsRef = useRef<HTMLDivElement>(null);

  // Timeframe options
  const timeframes = useMemo(() => [
    { value: '1m', label: '1m' },
    { value: '5m', label: '5m' },
    { value: '15m', label: '15m' },
    { value: '1h', label: '1h' },
    { value: '4h', label: '4h' },
    { value: '1D', label: '1D' },
    { value: '1W', label: '1W' },
    { value: '1M', label: '1M' },
  ], []);

  // Initialize chart
  useEffect(() => {
    if (!containerRef.current) return;

    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height,
      layout: {
        background: { type: 'solid' as ColorType, color: '#0a0e17' },
        textColor: '#9ca3af',
        fontFamily: '"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
        fontSize: 11,
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: 'rgba(55, 65, 81, 0.5)' },
        horzLines: { color: 'rgba(55, 65, 81, 0.5)' },
      },
      crosshair: {
        mode: 1, // Normal
        vertLine: { color: '#6b7280', width: 1, style: 2 },
        horzLine: { color: '#6b7280', width: 1, style: 2 },
      },
      rightPriceScale: {
        borderColor: 'rgba(55, 65, 81, 0.5)',
        scaleMargins: { top: 0.1, bottom: 0.25 },
        mode: 1, // Percentage
        autoScale: true,
      },
      leftPriceScale: {
        borderColor: 'rgba(55, 65, 81, 0.5)',
        visible: false,
      },
      timeScale: {
        borderColor: 'rgba(55, 65, 81, 0.5)',
        timeVisible: true,
        secondsVisible: false,
        fixLeftEdge: true,
        fixRightEdge: true,
      },
      localization: {
        locale: 'en-US',
        timeFormatter: (time: Time) => {
          const date = new Date((time as number) * 1000);
          return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
        },
      },
      handleScroll: {
        mouseWheel: true,
        pressedMouseMove: true,
        horzTouchDrag: true,
        vertTouchDrag: true,
      },
      handleScale: {
        mouseWheel: true,
        pinch: true,
        axisPressedMouseMove: { time: true, price: true },
      },
    });

    chartRef.current = chart;

    // Add candlestick series
    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: '#10b981',
      downColor: '#ef4444',
      borderUpColor: '#10b981',
      borderDownColor: '#ef4444',
      wickUpColor: '#10b981',
      wickDownColor: '#ef4444',
      priceFormat: {
        type: 'price',
        precision: 2,
        minMove: 0.01,
      },
    });
    candleSeriesRef.current = candleSeries as ISeriesApi<'Candlestick'>;

    // Add volume series (histogram)
    if (volumeData && volumeData.length > 0) {
      const volumeSeries = chart.addSeries(HistogramSeries, {
        color: '#6b7280',
        priceFormat: {
          type: 'volume',
        },
        priceScaleId: 'left',
        base: 0,
        visible: true,
        lastValueVisible: true,
        title: 'Volume',
        hitTestTolerance: 4,
      });
      volumeSeries.setData(volumeData);
      volumeSeriesRef.current = volumeSeries as ISeriesApi<'Histogram'>;
    }

    // Set initial data - use pure Yahoo Finance OHLC values exactly as returned
    // No merging with paper trading quotes - historical candles must remain unmodified
    candleSeries.setData(data);

    // Resize handler
    const resizeObserver = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.target === containerRef.current) {
          chart.applyOptions({ width: entry.contentRect.width });
        }
      }
    });

    if (containerRef.current) {
      resizeObserver.observe(containerRef.current);
    }

    // Crosshair move for tooltip
    chart.subscribeCrosshairMove((param) => {
      if (param.time && param.seriesData && param.seriesData.get(candleSeries)) {
        param.seriesData.get(candleSeries);
        // Could show tooltip here using candleData.open, candleData.high, candleData.low, candleData.close
      }
    });

    return () => {
      resizeObserver.disconnect();
      chart.remove();
      chartRef.current = null;
      candleSeriesRef.current = null;
      volumeSeriesRef.current = null;
    };
  }, []); // Only run once on mount

  // Update data when it changes
  useEffect(() => {
    if (candleSeriesRef.current && data.length > 0) {
      candleSeriesRef.current.setData(data);
    }
  }, [data]);

  // Update volume data
  useEffect(() => {
    if (volumeSeriesRef.current && volumeData && volumeData.length > 0) {
      volumeSeriesRef.current.setData(volumeData);
    }
  }, [volumeData]);

  // No real-time quote mutation of historical candles
  // Yahoo Finance OHLC values are preserved exactly as returned
  // Paper trading quotes are displayed separately in the Markets page UI

  // Handle timeframe change
  const handleTimeframeChange = (tf: string) => {
    onTimeframeChange?.(tf);
  };

  if (error) {
    return (
      <div className={cn('rounded-xl bg-bg-secondary border border-border-primary flex items-center justify-center', className)} style={{ height }}>
        <div className="text-center p-6">
          <svg className="w-12 h-12 mx-auto mb-4 text-accent-red/50" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
          </svg>
          <p className="text-text-muted">{error}</p>
        </div>
      </div>
    );
  }

  return (
    <div className={cn('bg-bg-secondary border border-border-primary rounded-xl overflow-hidden', className)}>
      {/* Chart Header with Timeframe Selector */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-border-primary bg-bg-tertiary/50">
        <div className="flex items-center gap-3">
          {symbol && (
            <h3 className="text-lg font-semibold text-text-primary">{symbol}</h3>
          )}
                  </div>

        <div className="flex items-center gap-1" ref={timeframeButtonsRef} role="group" aria-label="Chart timeframe">
          {timeframes.map((tf) => (
            <button
              key={tf.value}
              onClick={() => handleTimeframeChange(tf.value)}
              className={cn(
                'px-3 py-1.5 text-xs font-medium rounded-lg transition-all duration-200',
                'focus:outline-none focus:ring-2 focus:ring-accent-blue focus:ring-offset-2 focus:ring-offset-bg-tertiary',
                timeframe === tf.value
                  ? 'bg-accent-blue text-white shadow-sm'
                  : 'text-text-secondary hover:text-text-primary hover:bg-bg-primary'
              )}
              aria-pressed={timeframe === tf.value}
            >
              {tf.label}
            </button>
          ))}
        </div>
      </div>

      {/* Chart Container */}
      <div
        ref={containerRef}
        className="relative"
        style={{ height: height - 56, width: '100%' }}
        aria-label={`${symbol || 'Price'} candlestick chart`}
        role="img"
      >
        {loading && (
          <div className="absolute inset-0 flex items-center justify-center bg-bg-secondary/80 z-10">
            <div className="flex flex-col items-center gap-3">
              <svg className="animate-spin h-8 w-8 text-accent-blue" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" aria-hidden="true">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
              </svg>
              <span className="text-text-muted text-sm">Loading chart...</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}