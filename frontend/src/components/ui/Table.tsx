/** Table Component */

import type { HTMLAttributes, ReactNode } from 'react';
import { useMemo } from 'react';
import { cn } from '../../utils/cn';
import { formatCurrency, formatDecimal, formatPercentage, formatNumber } from '../../api/client';

export interface Column<T> {
  key: string;
  header: string;
  accessor: (row: T) => ReactNode | string | number;
  className?: string;
  headerClassName?: string;
  cellClassName?: string;
  sortable?: boolean;
  width?: string;
  align?: 'left' | 'center' | 'right';
  format?: 'currency' | 'percentage' | 'decimal' | 'number' | 'none';
}

export interface TableProps<T> extends HTMLAttributes<HTMLTableElement> {
  columns: Column<T>[];
  data: T[];
  keyExtractor: (row: T) => string;
  striped?: boolean;
  hoverable?: boolean;
  bordered?: boolean;
  compact?: boolean;
  emptyMessage?: string;
  loading?: boolean;
  sortColumn?: string;
  sortDirection?: 'asc' | 'desc';
  onSort?: (column: string) => void;
  onRowClick?: (row: T) => void;
  selectedKeys?: Set<string>;
  onSelectionChange?: (keys: Set<string>) => void;
  className?: string;
}

export function Table<T>({
  columns,
  data,
  keyExtractor,
  striped = true,
  hoverable = true,
  bordered = false,
  compact = false,
  emptyMessage = 'No data available',
  loading = false,
  sortColumn,
  sortDirection,
  onSort,
  onRowClick,
  selectedKeys,
  onSelectionChange,
  className,
  ...props
}: TableProps<T>) {
  const sortedData = useMemo(() => {
    if (!sortColumn || !onSort) return data;
    return [...data].sort((a, b) => {
      const col = columns.find(c => c.key === sortColumn);
      if (!col) return 0;

      const aVal = col.accessor(a);
      const bVal = col.accessor(b);

      const aStr = typeof aVal === 'string' ? aVal : String(aVal);
      const bStr = typeof bVal === 'string' ? bVal : String(bVal);

      const comparison = aStr.localeCompare(bStr, undefined, { numeric: true });
      return sortDirection === 'asc' ? comparison : -comparison;
    });
  }, [data, sortColumn, sortDirection, columns, onSort]);

  const handleRowClick = (row: T) => {
    if (onRowClick) onRowClick(row);
    if (onSelectionChange) {
      const key = keyExtractor(row);
      const newSelected = new Set(selectedKeys || []);
      if (newSelected.has(key)) {
        newSelected.delete(key);
      } else {
        newSelected.add(key);
      }
      onSelectionChange(newSelected);
    }
  };

  const isSelected = (row: T) => selectedKeys?.has(keyExtractor(row)) || false;

  if (loading) {
    return (
      <div className="relative" {...props}>
        <table className={cn('table w-full', className)} aria-busy="true">
          <thead>
            <tr>
              {columns.map((col) => (
                <th key={col.key} className={cn(
                  'table-th',
                  col.headerClassName
                )}>
                  {col.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <td colSpan={columns.length} className="table-td text-center">
                <div className="flex flex-col items-center gap-3 py-12">
                  <svg className="animate-spin h-8 w-8 text-brand" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" aria-hidden="true">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                  </svg>
                  <span>Loading...</span>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    );
  }

  return (
    <div className="table-container overflow-x-auto rounded-xl border border-border-primary bg-card" {...props}>
      <table className={cn('table w-full', className)} role="grid">
        <thead className="bg-bg-tertiary">
          <tr>
            {columns.map((col) => (
              <th
                key={col.key}
                className={cn(
                  'table-th',
                  col.sortable && 'cursor-pointer select-none hover:text-text-primary',
                  col.align === 'center' && 'text-center',
                  col.align === 'right' && 'text-right',
                  col.headerClassName
                )}
                style={{ width: col.width }}
                onClick={col.sortable ? () => onSort?.(col.key) : undefined}
                aria-sort={sortColumn === col.key ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
              >
                <div className="flex items-center gap-1">
                  {col.header}
                  {col.sortable && sortColumn === col.key && (
                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                      {sortDirection === 'asc' ? (
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 15l7-7 7 7" />
                      ) : (
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                      )}
                    </svg>
                  )}
                </div>
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border-primary">
          {sortedData.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="table-td text-center py-12 text-text-muted">
                {emptyMessage}
              </td>
            </tr>
          ) : (
            sortedData.map((row, rowIndex) => {
              const key = keyExtractor(row);
              const selected = isSelected(row);

              return (
                <tr
                  key={key}
                  className={cn(
                    'table-row transition-colors duration-150',
                    striped && rowIndex % 2 === 1 && 'bg-bg-tertiary/50',
                    hoverable && 'hover:bg-bg-tertiary',
                    selected && 'bg-brand-bg',
                    onRowClick && 'cursor-pointer',
                    compact && 'table-row-compact'
                  )}
                  onClick={() => handleRowClick(row)}
                  tabIndex={onRowClick ? 0 : undefined}
                  onKeyDown={(e) => {
                    if (onRowClick && (e.key === 'Enter' || e.key === ' ')) {
                      e.preventDefault();
                      handleRowClick(row);
                    }
                  }}
                  aria-selected={selected}
                >
                  {columns.map((col) => {
                    let value = col.accessor(row);

                    // Apply formatting if specified
                    if (col.format !== 'none' && typeof value === 'string') {
                      switch (col.format) {
                        case 'currency':
                          value = formatCurrency(value);
                          break;
                        case 'percentage':
                          value = formatPercentage(value);
                          break;
                        case 'decimal':
                          value = formatDecimal(value);
                          break;
                        case 'number':
                          value = formatNumber(value);
                          break;
                      }
                    }

                    return (
                      <td
                        key={col.key}
                        className={cn(
                          'table-td',
                          col.align === 'center' && 'text-center',
                          col.align === 'right' && 'text-right',
                          col.cellClassName
                        )}
                      >
                        {typeof value === 'string' || typeof value === 'number' ? (
                          <span>{value}</span>
                        ) : (
                          value
                        )}
                      </td>
                    );
                  })}
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}

// Re-export formatting functions for convenience
export { formatCurrency, formatDecimal, formatPercentage, formatNumber };