# Phase 1: Global Design Foundation - Implementation Plan

## Executive Summary

Replace the existing "Liquid Glass Design System" (1,625 lines in `src/index.css`) with a unified, premium dark financial workstation design system built on **Astryx by Meta** + **Hallmark** principles. The new system will use dark charcoal/graphite/neutral grey as the base palette with green/red ONLY for financial meaning (P&L, positions, risk).

---

## 1. Design Token Architecture

### 1.1 Color Palette (Dark-First, Financial-Semantic)

```css
:root {
  /* === BASE NEUTRALS (Charcoal/Graphite) === */
  --color-bg-primary:     #0a0d10;   /* Deepest charcoal - page background */
  --color-bg-secondary:   #111519;   /* Card/surface background */
  --color-bg-tertiary:    #1a1f26;   /* Elevated surfaces, modals, dropdowns */
  --color-bg-hover:       #1e242d;   /* Hover states */
  --color-bg-active:      #242b35;   /* Active/pressed states */
  --color-bg-input:       #0d1116;   /* Input backgrounds */

  /* === BORDERS === */
  --color-border-primary:   #252d38;  /* Default borders */
  --color-border-secondary: #2e3845;  /* Hover/focus borders */
  --color-border-focus:     #00d47e;  /* Focus ring - financial green */
  --color-border-error:     #ff4757;  /* Error state - financial red */

  /* === TEXT === */
  --color-text-primary:     #e8eaed;   /* Primary content */
  --color-text-secondary:   #9aa4ae;   /* Secondary labels */
  --color-text-muted:       #6b7580;   /* Placeholder, disabled */
  --color-text-inverse:     #0a0d10;   /* On green/red backgrounds */

  /* === FINANCIAL SEMANTIC COLORS (ONLY green/red for meaning) === */
  --color-profit:        #00d47e;   /* Green - profit, long, buy, positive */
  --color-profit-bg:     #003d26;   /* 15% opacity on bg-primary */
  --color-profit-border: #005a36;   /* 30% opacity */
  --color-profit-text:   #00d47e;

  --color-loss:          #ff4757;   /* Red - loss, short, sell, negative */
  --color-loss-bg:       #3d0d14;   /* 15% opacity on bg-primary */
  --color-loss-border:   #5a1a22;   /* 30% opacity */
  --color-loss-text:     #ff4757;

  --color-warning:       #ffb800;   /* Amber - warning, attention (sparingly) */
  --color-warning-bg:    #3d2f00;
  --color-warning-border:#5a4700;
  --color-warning-text:  #ffb800;

  --color-info:          #00b4d8;   /* Cyan - neutral info (charts, gridlines) */
  --color-info-bg:       #002d3d;
  --color-info-border:   #00455a;
  --color-info-text:     #00b4d8;

  /* === BRAND ACCENT (Single, used sparingly for primary actions) === */
  --color-brand:         #00d47e;   /* Align with profit green - unified */
  --color-brand-hover:   #00e68a;
  --color-brand-active:  #00b86b;
  --color-brand-bg:      #003d26;
  --color-brand-border:  #005a36;
  --color-brand-text:    #0a0d10;

  /* === CHARTS (Recharts/Lightweight Charts) === */
  --chart-grid:          #252d38;
  --chart-axis:          #6b7580;
  --chart-tooltip-bg:    #0d1116;
  --chart-tooltip-border:#252d38;
  --chart-crosshair:     #2e3845;

  /* === SHADOWS (Layered depth, no "glow") === */
  --shadow-xs:  0 1px 2px rgba(0,0,0,0.3);
  --shadow-sm:  0 2px 4px rgba(0,0,0,0.35);
  --shadow-md:  0 4px 12px rgba(0,0,0,0.4);
  --shadow-lg:  0 8px 24px rgba(0,0,0,0.45);
  --shadow-xl:  0 16px 48px rgba(0,0,0,0.5);
  --shadow-focus: 0 0 0 3px var(--color-border-focus);

  /* === RADIUS (8pt grid aligned) === */
  --radius-xs:  2px;
  --radius-sm:  4px;
  --radius-md:  6px;
  --radius-lg:  8px;
  --radius-xl:  12px;
  --radius-2xl: 16px;
  --radius-full: 9999px;

  /* === SPACING (8pt base unit) === */
  --space-0: 0;
  --space-1: 4px;   /* 0.5x */
  --space-2: 8px;   /* 1x - BASE */
  --space-3: 12px;  /* 1.5x */
  --space-4: 16px;  /* 2x */
  --space-5: 20px;  /* 2.5x */
  --space-6: 24px;  /* 3x */
  --space-8: 32px;  /* 4x */
  --space-10: 40px; /* 5x */
  --space-12: 48px; /* 6x */
  --space-16: 64px; /* 8x */
  --space-20: 80px; /* 10x */
  --space-24: 96px; /* 12x */

  /* === TYPOGRAPHY === */
  --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  --font-mono: 'JetBrains Mono', 'Fira Code', 'SF Mono', monospace;
  --font-display: 'Space Grotesk', var(--font-sans);

  --text-xs:    0.75rem;  /* 12px */
  --text-sm:    0.875rem; /* 14px */
  --text-base:  1rem;     /* 16px */
  --text-lg:    1.125rem; /* 18px */
  --text-xl:    1.25rem;  /* 20px */
  --text-2xl:   1.5rem;   /* 24px */
  --text-3xl:   1.875rem; /* 30px */
  --text-4xl:   2.25rem;  /* 36px */

  --font-light:   300;
  --font-normal:  400;
  --font-medium:  500;
  --font-semibold:600;
  --font-bold:    700;

  --leading-tight:  1.1;
  --leading-snug:   1.375;
  --leading-normal: 1.5;
  --leading-relaxed: 1.625;

  /* === TRANSITIONS === */
  --transition-fast:  100ms ease;
  --transition-base:  150ms ease;
  --transition-slow:  250ms ease;

  /* === Z-INDEX LAYERS === */
  --z-base:      0;
  --z-dropdown:  100;
  --z-sticky:    200;
  --z-modal:     300;
  --z-popover:   400;
  --z-tooltip:   500;
  --z-toast:     600;

  /* === LAYOUT === */
  --sidebar-width:        260px;
  --sidebar-collapsed:    72px;
  --topnav-height:        56px;
  --content-max-width:    1440px;
  --container-padding:    var(--space-6);
}
```

### 1.2 Light Theme Override (System Preference)

```css
@media (prefers-color-scheme: light) {
  :root:not([data-theme="dark"]) {
    --color-bg-primary:     #f8fafc;
    --color-bg-secondary:   #ffffff;
    --color-bg-tertiary:    #f1f5f9;
    --color-bg-hover:       #e2e8f0;
    --color-bg-active:      #cbd5e1;
    --color-bg-input:       #ffffff;

    --color-border-primary:   #e2e8f0;
    --color-border-secondary: #cbd5e1;
    --color-border-focus:     #00b86b;
    --color-border-error:     #dc2626;

    --color-text-primary:     #0f172a;
    --color-text-secondary:   #475569;
    --color-text-muted:       #94a3b8;
    --color-text-inverse:     #ffffff;

    --color-profit:        #059669;
    --color-profit-bg:     #d1fae5;
    --color-profit-border: #a7f3d0;
    --color-profit-text:   #065f46;

    --color-loss:          #dc2626;
    --color-loss-bg:       #fee2e2;
    --color-loss-border:   #fecaca;
    --color-loss-text:     #991b1b;

    --color-warning:       #d97706;
    --color-warning-bg:    #fef3c7;
    --color-warning-border:#fde68a;
    --color-warning-text:  #92400e;

    --color-info:          #0891b2;
    --color-info-bg:       #cffafe;
    --color-info-border:   #a5f3fc;
    --color-info-text:     #164e63;

    --color-brand:         #059669;
    --color-brand-hover:   #047857;
    --color-brand-active:  #065f46;
    --color-brand-bg:      #d1fae5;
    --color-brand-border:  #a7f3d0;
    --color-brand-text:    #ffffff;

    --chart-grid:          #e2e8f0;
    --chart-axis:          #64748b;
    --chart-tooltip-bg:    #ffffff;
    --chart-tooltip-border:#e2e8f0;
    --chart-crosshair:     #cbd5e1;

    --shadow-xs:  0 1px 2px rgba(15,23,42,0.08);
    --shadow-sm:  0 2px 4px rgba(15,23,42,0.1);
    --shadow-md:  0 4px 12px rgba(15,23,42,0.12);
    --shadow-lg:  0 8px 24px rgba(15,23,42,0.15);
    --shadow-xl:  0 16px 48px rgba(15,23,42,0.18);
    --shadow-focus: 0 0 0 3px var(--color-border-focus);

    color-scheme: light;
  }
}

:root[data-theme="light"] { /* same as above */ }
:root[data-theme="dark"] { color-scheme: dark; }
```

---

## 2. Typography Scale

```css
/* Display - Page titles, major sections */
.text-display-xl { font: 700 var(--text-4xl)/var(--leading-tight) var(--font-display); letter-spacing: -0.02em; }
.text-display-lg { font: 600 var(--text-3xl)/var(--leading-tight) var(--font-display); letter-spacing: -0.01em; }
.text-display-md { font: 600 var(--text-2xl)/var(--leading-snug) var(--font-display); }
.text-display-sm { font: 500 var(--text-xl)/var(--leading-snug) var(--font-display); }

/* Headings - Section headers */
.text-h1 { font: 600 var(--text-2xl)/var(--leading-snug) var(--font-sans); }
.text-h2 { font: 600 var(--text-xl)/var(--leading-snug) var(--font-sans); }
.text-h3 { font: 600 var(--text-lg)/var(--leading-snug) var(--font-sans); }
.text-h4 { font: 600 var(--text-base)/var(--leading-snug) var(--font-sans); }

/* Body */
.text-body-lg { font: 400 var(--text-lg)/var(--leading-relaxed) var(--font-sans); }
.text-body { font: 400 var(--text-base)/var(--leading-normal) var(--font-sans); }
.text-body-sm { font: 400 var(--text-sm)/var(--leading-normal) var(--font-sans); }
.text-body-xs { font: 400 var(--text-xs)/var(--leading-normal) var(--font-sans); }

/* Mono - Financial data, codes, prices */
.text-mono-xl { font: 600 var(--text-2xl)/var(--leading-tight) var(--font-mono); tabular-nums; }
.text-mono-lg { font: 600 var(--text-xl)/var(--leading-tight) var(--font-mono); tabular-nums; }
.text-mono { font: 500 var(--text-base)/var(--leading-tight) var(--font-mono); tabular-nums; }
.text-mono-sm { font: 500 var(--text-sm)/var(--leading-tight) var(--font-mono); tabular-nums; }
.text-mono-xs { font: 500 var(--text-xs)/var(--leading-tight) var(--font-mono); tabular-nums; }

/* Labels - UI labels, form labels */
.text-label-lg { font: 500 var(--text-sm)/var(--leading-normal) var(--font-sans); letter-spacing: 0.01em; text-transform: uppercase; }
.text-label { font: 500 var(--text-xs)/var(--leading-normal) var(--font-sans); letter-spacing: 0.02em; text-transform: uppercase; }
.text-label-sm { font: 500 var(--text-xs)/var(--leading-normal) var(--font-sans); letter-spacing: 0.03em; text-transform: uppercase; }
```

---

## 3. Surface Hierarchy

| Layer | Token | Use Case |
|-------|-------|----------|
| Base | `bg-primary` | Page background |
| Card | `bg-secondary` | Standard cards, panels |
| Elevated | `bg-tertiary` | Modals, dropdowns, tooltips, popovers |
| Interactive | `bg-hover` / `bg-active` | Hover/active states on cards, rows |
| Input | `bg-input` | Form inputs, selects, textareas |

**Border Rules:**
- Cards: `border-primary`
- Elevated: `border-secondary` + `shadow-md`
- Focus: `border-focus` + `shadow-focus`
- Error: `border-error` + `shadow-focus` (with error color)

---

## 4. Component Token Mappings

### 4.1 Button Variants

| Variant | Background | Border | Text | Hover | Active |
|---------|-----------|--------|------|-------|--------|
| Primary | `brand` | `brand-border` | `brand-text` | `brand-hover` | `brand-active` |
| Secondary | `bg-tertiary` | `border-secondary` | `text-primary` | `bg-hover` | `bg-active` |
| Ghost | `transparent` | `transparent` | `text-secondary` | `bg-hover` | `bg-active` |
| Danger | `loss-bg` | `loss-border` | `loss-text` | `loss-bg/80` | `loss-bg/60` |
| Profit | `profit-bg` | `profit-border` | `profit-text` | `profit-bg/80` | `profit-bg/60` |

**Sizes:** `sm` (32px, space-2/space-3), `md` (40px, space-3/space-4), `lg` (48px, space-4/space-6)

### 4.2 Input / Select / Textarea

```css
.input-base {
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-md);
  color: var(--color-text-primary);
  font: var(--text-body);
  padding: var(--space-2) var(--space-3);
  transition: border-color var(--transition-fast), box-shadow var(--transition-fast);
}
.input-base:focus {
  border-color: var(--color-border-focus);
  box-shadow: var(--shadow-focus);
  outline: none;
}
.input-base::placeholder { color: var(--color-text-muted); }
.input-base:disabled { opacity: 0.5; cursor: not-allowed; }
.input-base.error { border-color: var(--color-border-error); }
```

### 4.3 Table

```css
.table-container { overflow-x: auto; }
.table { width: 100%; border-collapse: collapse; font: var(--text-body-sm); }
.table th {
  text-align: left;
  padding: var(--space-2) var(--space-3);
  font: var(--text-label);
  color: var(--color-text-muted);
  background: var(--color-bg-secondary);
  border-bottom: 1px solid var(--color-border-primary);
  white-space: nowrap;
}
.table td {
  padding: var(--space-2) var(--space-3);
  border-bottom: 1px solid var(--color-border-primary);
  color: var(--color-text-primary);
  vertical-align: middle;
}
.table tbody tr { transition: background var(--transition-fast); }
.table tbody tr:hover { background: var(--color-bg-hover); }
.table .numeric { font: var(--text-mono-sm); text-align: right; }
.table .profit { color: var(--color-profit); }
.table .loss { color: var(--color-loss); }
```

### 4.4 Card

```css
.card {
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg);
  padding: var(--space-4);
  transition: border-color var(--transition-fast), box-shadow var(--transition-fast);
}
.card:hover {
  border-color: var(--color-border-secondary);
  box-shadow: var(--shadow-sm);
}
.card.elevated {
  background: var(--color-bg-tertiary);
  border-color: var(--color-border-secondary);
  box-shadow: var(--shadow-md);
}
```

### 4.5 Badge / Status Indicators

| Variant | Background | Border | Text | Icon |
|---------|-----------|--------|------|------|
| Profit | `profit-bg` | `profit-border` | `profit-text` | ▲ |
| Loss | `loss-bg` | `loss-border` | `loss-text` | ▼ |
| Warning | `warning-bg` | `warning-border` | `warning-text` | ● |
| Info | `info-bg` | `info-border` | `info-text` | ● |
| Neutral | `bg-tertiary` | `border-primary` | `text-secondary` | ● |
| Success | `profit-bg` | `profit-border` | `profit-text` | ✓ |
| Error | `loss-bg` | `loss-border` | `loss-text` | ✗ |

---

## 5. Chart Theme (Recharts + Lightweight Charts)

```javascript
// Recharts theme
const CHART_THEME = {
  colors: [
    '#00d47e',  // profit green - primary series
    '#ff4757',  // loss red - secondary series
    '#00b4d8',  // info cyan - tertiary
    '#ffb800',  // warning amber - quaternary
    '#6b7580',  // muted - quinary
  ],
  background: 'transparent',
  grid: { stroke: 'var(--chart-grid)', strokeDasharray: '4 4' },
  axis: { stroke: 'var(--chart-axis)', fontSize: 11, fill: 'var(--color-text-muted)' },
  tooltip: {
    background: 'var(--chart-tooltip-bg)',
    border: '1px solid var(--chart-tooltip-border)',
    borderRadius: 'var(--radius-md)',
    boxShadow: 'var(--shadow-lg)',
  },
  crosshair: { stroke: 'var(--chart-crosshair)', strokeDasharray: '2 2' },
};

// Lightweight Charts theme
const LWC_THEME = {
  layout: {
    background: { type: 'solid', color: 'transparent' },
    textColor: 'var(--color-text-primary)',
    fontSize: 12,
    fontFamily: 'var(--font-sans)',
  },
  grid: {
    vertLines: { color: 'var(--chart-grid)', style: 2 },
    horzLines: { color: 'var(--chart-grid)', style: 2 },
  },
  crosshair: {
    mode: 1,
    vertLine: { color: 'var(--chart-crosshair)', width: 1, style: 2 },
    horzLine: { color: 'var(--chart-crosshair)', width: 1, style: 2 },
  },
  priceScale: {
    borderColor: 'var(--chart-axis)',
    textColor: 'var(--color-text-muted)',
  },
  timeScale: {
    borderColor: 'var(--chart-axis)',
    textColor: 'var(--color-text-muted)',
  },
  candlestick: {
    upColor: 'var(--color-profit)',
    downColor: 'var(--color-loss)',
    borderUpColor: 'var(--color-profit)',
    borderDownColor: 'var(--color-loss)',
    wickUpColor: 'var(--color-profit)',
    wickDownColor: 'var(--color-loss)',
  },
};
```

---

## 6. Implementation Files to Create/Modify

### 6.1 New Files

| File | Purpose |
|------|---------|
| `src/styles/tokens.css` | All design tokens (CSS custom properties) |
| `src/styles/typography.css` | Typography scale utilities |
| `src/styles/surfaces.css` | Surface hierarchy utilities |
| `src/styles/components.css` | Component token mappings (buttons, inputs, tables, cards, badges) |
| `src/styles/charts.css` | Chart theme tokens |
| `src/styles/global.css` | Reset, base styles, focus-visible, scrollbar |
| `src/styles/index.css` | Main entry - imports all above |
| `src/components/ui/ThemeProvider.tsx` | Theme context + initialization |
| `src/components/ui/ChartThemes.tsx` | Recharts/LWC theme providers |

### 6.2 Files to Modify

| File | Changes |
|------|---------|
| `src/index.css` | **REPLACE** entirely with `@import './styles/index.css'` |
| `src/main.tsx` | Wrap app with `ThemeProvider` |
| `src/components/layout/AppShell.tsx` | Update sidebar/topnav to use new tokens |
| `src/components/layout/Sidebar.tsx` | New tokens, collapsed/expanded states |
| `src/components/layout/TopNav.tsx` | New tokens, dropdowns, modals |
| All 10 page components | Replace custom CSS classes with design token utilities |
| All shared UI components (`components/ui/*`) | Rewrite to use new token system |
| Chart components | Apply new chart themes |

---

## 7. Migration Strategy

### Step 1: Foundation (Day 1)
1. Create `src/styles/` directory structure
2. Write `tokens.css` with complete token system
3. Write `typography.css`, `surfaces.css`, `components.css`, `charts.css`, `global.css`
4. Create `styles/index.css` importing all
5. Replace `src/index.css` with single import

### Step 2: Theme Infrastructure (Day 1)
1. Create `ThemeProvider` with:
   - `theme` state (light/dark/system)
   - `localStorage` persistence
   - `document.documentElement` attribute management
   - System preference listener
2. Wrap app in `main.tsx`

### Step 3: Layout Components (Day 2)
1. Update `AppShell.tsx` - new tokens for sidebar, main, topnav
2. Update `Sidebar.tsx` - new tokens, icon-only collapsed state
3. Update `TopNav.tsx` - new tokens, dropdown menus, search

### Step 4: Shared UI Components (Day 2-3)
Rewrite each in `components/ui/`:
- `Button.tsx` - variants, sizes, loading states
- `Card.tsx` - surface variants, padding options
- `Input.tsx` / `Textarea.tsx` / `Select.tsx` - consistent base
- `Table.tsx` - new table tokens, sortable, selectable
- `Tabs.tsx` - new token styles, animated indicator
- `Badge.tsx` - semantic variants (profit/loss/warning/info/neutral)
- `Switch.tsx` - new token styles
- `Tooltip.tsx` / `Popover.tsx` / `Dropdown.tsx` - elevated surfaces
- `Modal.tsx` - elevated surface, focus trap, portal
- `Toast.tsx` / `Toaster.tsx` - semantic colors, animations

### Step 5: Page Migration (Day 3-5)
Migrate each page to use new component library + design tokens:
1. Overview (simplest - metric cards, charts)
2. Markets (complex - chart, tables, panels)
3. Watchlist
4. Predictions
5. Strategies
6. Backtesting
7. Portfolio
8. Risk Management
9. Paper Trading
10. Settings (most complex - 8 tabs, many forms)

### Step 6: Chart Integration (Day 4)
1. Create `ChartThemes.tsx` with Recharts/LWC providers
2. Update `CandlestickChart.tsx` with LWC theme
3. Update `AnalyticsCharts.tsx` with Recharts theme
4. Verify all charts render correctly in dark/light

---

## 8. Quality Gates (Hallmark)

After each step, run:
```bash
# TypeScript
npm run typecheck

# Build
npm run build

# Lint
npm run lint

# Hallmark sloplint (AI-slop detection)
node C:\Users\bishw\.claude\skills\hallmark\scripts\sloplint.mjs src/

# Hallmark floor rules check
node C:\Users\bishw\.claude\skills\hallmark\scripts\refcheck.mjs src/
```

**Floor Rules to Enforce:**
1. No purple gradients, neon, glow effects
2. No emoji in UI text
3. No "✨", "New", "Pro" badges
4. No generic SaaS landing page patterns
5. Financial green/red ONLY for P&L meaning
6. 8pt spacing grid everywhere
7. Consistent radius scale
8. Proper focus-visible states
9. Reduced motion support
10. Dark-first, light-second

---

## 9. Acceptance Criteria for Phase 1

- [ ] All design tokens defined in `tokens.css`
- [ ] Typography scale implemented and used
- [ ] Surface hierarchy working (base/card/elevated/input)
- [ ] All 11 shared UI components rewritten with new tokens
- [ ] Layout components (AppShell, Sidebar, TopNav) use new tokens
- [ ] Theme switching works (light/dark/system)
- [ ] Charts use new themes (Recharts + Lightweight Charts)
- [ ] TypeScript compiles with 0 errors
- [ ] Production build succeeds
- [ ] Hallmark sloplint passes (0 AI-slop violations)
- [ ] Hallmark floor rules pass (16/16)
- [ ] All 10 pages visually consistent at desktop/tablet/phone

---

## 10. Rollback Plan

If issues arise:
1. Git revert `src/index.css` to original Liquid Glass system
2. Remove `src/styles/` directory
3. Remove `ThemeProvider` from `main.tsx`
4. Restore original UI components from git history

---

**Next Step:** Begin implementation with Step 1 (Foundation) - create the `src/styles/` directory and token files.