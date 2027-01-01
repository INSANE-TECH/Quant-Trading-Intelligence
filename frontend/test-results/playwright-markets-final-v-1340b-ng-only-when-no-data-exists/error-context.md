# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: playwright-markets-final-verification.test.ts >> Markets Page Final Verification >> LOAD-001: Initial loading only when no data exists
- Location: playwright-markets-final-verification.test.ts:37:3

# Error details

```
Error: expect(locator).not.toBeVisible() failed

Locator:  locator('[data-testid="chart-full-loading"], [data-testid="table-full-loading"]').first()
Expected: not visible
Received: visible
Timeout:  5000ms

Call log:
  - Expect "not toBeVisible" locator('[data-testid="chart-full-loading"], [data-testid="table-full-loading"]').first() with timeout 5000ms
  - waiting for locator('[data-testid="chart-full-loading"], [data-testid="table-full-loading"]').first()
    13 × locator resolved to <div data-testid="chart-full-loading" class="h-full flex items-center justify-center">…</div>
       - unexpected value "visible"

```

```yaml
- text: Loading chart data...
```

# Test source

```ts
  1   | import { test, expect } from '@playwright/test';
  2   | 
  3   | test.describe('Markets Page Final Verification', () => {
  4   |   const SYMBOLS = ['AAPL', 'MSFT', 'GOOGL'];
  5   |   let networkRequests: { url: string; timestamp: number; method: string }[] = [];
  6   | 
  7   |   test.beforeEach(async ({ page }) => {
  8   |     // Navigate to about:blank first to allow storage clearing
  9   |     await page.goto('about:blank');
  10  |     await page.context().clearCookies();
  11  |     await page.evaluate(() => {
  12  |       try { localStorage.clear(); } catch {}
  13  |       try { sessionStorage.clear(); } catch {}
  14  |     });
  15  | 
  16  |     networkRequests = [];
  17  |     page.on('request', (request) => {
  18  |       const url = request.url();
  19  |       if (url.includes('/paper/market/quote') || url.includes('/api/v1/market/quotes/batch') || url.includes('/paper/orders')) {
  20  |         networkRequests.push({
  21  |           url: request.url(),
  22  |           timestamp: Date.now(),
  23  |           method: request.method(),
  24  |         });
  25  |       }
  26  |     });
  27  | 
  28  |     // Listen for console logs
  29  |     page.on('console', msg => {
  30  |       if (msg.type() === 'log' && (msg.text().includes('Buy order') || msg.text().includes('Sell order') || msg.text().includes('ORDER'))) {
  31  |         console.log(`CONSOLE: ${msg.text()}`);
  32  |       }
  33  |     });
  34  |   });
  35  | 
  36  |   // LOAD tests MUST run first to test initial loading state before cache is populated
  37  |   test('LOAD-001: Initial loading only when no data exists', async ({ page }) => {
  38  |     // Navigate to markets page (not reload with networkidle - that waits for data before render)
  39  |     await page.goto('http://localhost:5173/markets', { waitUntil: 'domcontentloaded' });
  40  | 
  41  |     // Should show initial loading spinner immediately (before data loads)
  42  |     const loadingSpinner = page.locator('[data-testid="chart-full-loading"], [data-testid="table-full-loading"]').first();
  43  |     await expect(loadingSpinner).toBeVisible({ timeout: 5000 });
  44  | 
  45  |     // Wait for data to load
  46  |     await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });
  47  | 
  48  |     // Loading spinner should disappear
> 49  |     await expect(loadingSpinner).not.toBeVisible({ timeout: 5000 });
      |                                      ^ Error: expect(locator).not.toBeVisible() failed
  50  |   });
  51  | 
  52  |   test('LOAD-002: Background refetching does not show full-page loading', async ({ page }) => {
  53  |     await page.goto('http://localhost:5173/markets');
  54  |     await page.waitForLoadState('networkidle');
  55  |     await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });
  56  | 
  57  |     // Wait for background refetch (quote polls at 15s)
  58  |     await page.waitForTimeout(20000);
  59  | 
  60  |     // Full-page loading should NOT be visible during background refetch
  61  |     const fullPageLoading = page.locator('[data-testid="chart-full-loading"], [data-testid="table-full-loading"]').first();
  62  |     await expect(fullPageLoading).not.toBeVisible({ timeout: 2000 });
  63  | 
  64  |     // Content should remain visible
  65  |     await expect(page.locator('[data-testid="selected-symbol"]')).toBeVisible();
  66  |     await expect(page.locator('text=SIMULATED').first()).toBeVisible();
  67  |   });
  68  | 
  69  |   test('LOAD-003: Previous data preserved on errors', async ({ page }) => {
  70  |     await page.goto('http://localhost:5173/markets');
  71  |     await page.waitForLoadState('networkidle');
  72  |     await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });
  73  | 
  74  |     // Get initial quote data
  75  |     const initialPrice = await page.locator('[data-testid="selected-symbol"]').textContent();
  76  | 
  77  |     // Block network requests to simulate error
  78  |     await page.route('**/paper/market/quote/**', route => route.abort());
  79  |     await page.route('**/api/v1/market/quotes/batch**', route => route.abort());
  80  | 
  81  |     // Wait for stale time to pass (stale indicator triggers at 30s for quotes, 60s for batch)
  82  |     await page.waitForTimeout(35000);
  83  | 
  84  |     // Data should still be visible (preserved from previous successful fetch)
  85  |     await expect(page.locator('[data-testid="selected-symbol"]')).toHaveText(initialPrice || '');
  86  | 
  87  |     // Stale indicator should appear (using data-testid)
  88  |     const staleIndicator = page.locator('[data-testid="quote-stale-indicator"], [data-testid="batch-stale-indicator"]').first();
  89  |     await expect(staleIndicator).toBeVisible({ timeout: 10000 });
  90  |   });
  91  | 
  92  |   // POLLING tests - after LOAD tests
  93  |   test('POL-001: Polling intervals are 15s for quote and 30s for batch', async ({ page }) => {
  94  |     await page.goto('http://localhost:5173/markets');
  95  |     await page.waitForLoadState('networkidle');
  96  | 
  97  |     // Wait for initial data load
  98  |     await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });
  99  | 
  100 |     // Clear initial requests
  101 |     const initialRequestCount = networkRequests.length;
  102 | 
  103 |     // Wait 65 seconds to capture at least 4 quote polls (15s each) and 2 batch polls (30s each)
  104 |     await page.waitForTimeout(65000);
  105 | 
  106 |     const quoteRequests = networkRequests.filter(r => r.url.includes('/paper/market/quote/') && r.timestamp > Date.now() - 65000);
  107 |     const batchRequests = networkRequests.filter(r => r.url.includes('/api/v1/market/quotes/batch') && r.timestamp > Date.now() - 65000);
  108 | 
  109 |     console.log(`Quote requests in 65s: ${quoteRequests.length}`);
  110 |     console.log(`Batch requests in 65s: ${batchRequests.length}`);
  111 | 
  112 |     // Should have ~4-5 quote requests (every 15s) and ~2-3 batch requests (every 30s)
  113 |     expect(quoteRequests.length).toBeGreaterThanOrEqual(3);
  114 |     expect(quoteRequests.length).toBeLessThanOrEqual(6);
  115 |     expect(batchRequests.length).toBeGreaterThanOrEqual(1);
  116 |     expect(batchRequests.length).toBeLessThanOrEqual(4);
  117 | 
  118 |     // Verify intervals are approximately correct
  119 |     if (quoteRequests.length >= 2) {
  120 |       const intervals = [];
  121 |       for (let i = 1; i < quoteRequests.length; i++) {
  122 |         intervals.push(quoteRequests[i].timestamp - quoteRequests[i-1].timestamp);
  123 |       }
  124 |       const avgInterval = intervals.reduce((a, b) => a + b, 0) / intervals.length;
  125 |       console.log(`Average quote poll interval: ${avgInterval}ms`);
  126 |       expect(avgInterval).toBeGreaterThan(12000);
  127 |       expect(avgInterval).toBeLessThan(18000);
  128 |     }
  129 |   });
  130 | 
  131 |   test('POL-002: No duplicate polling - single quote/batch request per interval', async ({ page }) => {
  132 |     await page.goto('http://localhost:5173/markets');
  133 |     await page.waitForLoadState('networkidle');
  134 |     await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });
  135 | 
  136 |     networkRequests = [];
  137 |     await page.waitForTimeout(35000);
  138 | 
  139 |     // Check for duplicate requests within 2 second windows
  140 |     const quoteRequests = networkRequests.filter(r => r.url.includes('/paper/market/quote/'));
  141 |     const batchRequests = networkRequests.filter(r => r.url.includes('/api/v1/market/quotes/batch'));
  142 | 
  143 |     // Group by 2-second windows and ensure max 1 request per window per type
  144 |     const checkDuplicates = (requests: typeof networkRequests, type: string) => {
  145 |       const windows = new Map<number, number>();
  146 |       for (const req of requests) {
  147 |         const window = Math.floor(req.timestamp / 2000);
  148 |         windows.set(window, (windows.get(window) || 0) + 1);
  149 |       }
```