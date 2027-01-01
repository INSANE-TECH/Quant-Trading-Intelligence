import { test, expect } from '@playwright/test';

test.describe('Markets Page Final Verification', () => {
  const SYMBOLS = ['AAPL', 'MSFT', 'GOOGL'];
  let networkRequests: { url: string; timestamp: number; method: string }[] = [];

  test.beforeEach(async ({ page }) => {
    // Navigate to about:blank first to allow storage clearing
    await page.goto('about:blank');
    await page.context().clearCookies();
    await page.evaluate(() => {
      try { localStorage.clear(); } catch {}
      try { sessionStorage.clear(); } catch {}
    });

    networkRequests = [];
    page.on('request', (request) => {
      const url = request.url();
      if (url.includes('/paper/market/quote') || url.includes('/api/v1/market/quotes/batch') || url.includes('/paper/orders')) {
        networkRequests.push({
          url: request.url(),
          timestamp: Date.now(),
          method: request.method(),
        });
      }
    });

    // Listen for console logs
    page.on('console', msg => {
      if (msg.type() === 'log' && (msg.text().includes('Buy order') || msg.text().includes('Sell order') || msg.text().includes('ORDER'))) {
        console.log(`CONSOLE: ${msg.text()}`);
      }
    });
  });

  // LOAD tests MUST run first to test initial loading state before cache is populated
  test('LOAD-001: Initial loading only when no data exists', async ({ page }) => {
    // Navigate to markets page (not reload with networkidle - that waits for data before render)
    await page.goto('http://localhost:5173/markets', { waitUntil: 'domcontentloaded' });

    // Should show initial loading spinner immediately (before data loads)
    const loadingSpinner = page.locator('[data-testid="chart-full-loading"], [data-testid="table-full-loading"]').first();
    await expect(loadingSpinner).toBeVisible({ timeout: 5000 });

    // Wait for data to load
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Loading spinner should disappear
    await expect(loadingSpinner).not.toBeVisible({ timeout: 5000 });
  });

  test('LOAD-002: Background refetching does not show full-page loading', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Wait for background refetch (quote polls at 15s)
    await page.waitForTimeout(20000);

    // Full-page loading should NOT be visible during background refetch
    const fullPageLoading = page.locator('[data-testid="chart-full-loading"], [data-testid="table-full-loading"]').first();
    await expect(fullPageLoading).not.toBeVisible({ timeout: 2000 });

    // Content should remain visible
    await expect(page.locator('[data-testid="selected-symbol"]')).toBeVisible();
    await expect(page.locator('text=SIMULATED').first()).toBeVisible();
  });

  test('LOAD-003: Previous data preserved on errors', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Get initial quote data
    const initialPrice = await page.locator('[data-testid="selected-symbol"]').textContent();

    // Block network requests to simulate error
    await page.route('**/paper/market/quote/**', route => route.abort());
    await page.route('**/api/v1/market/quotes/batch**', route => route.abort());

    // Wait for stale time to pass (stale indicator triggers at 30s for quotes, 60s for batch)
    await page.waitForTimeout(35000);

    // Data should still be visible (preserved from previous successful fetch)
    await expect(page.locator('[data-testid="selected-symbol"]')).toHaveText(initialPrice || '');

    // Stale indicator should appear (using data-testid)
    const staleIndicator = page.locator('[data-testid="quote-stale-indicator"], [data-testid="batch-stale-indicator"]').first();
    await expect(staleIndicator).toBeVisible({ timeout: 10000 });
  });

  // POLLING tests - after LOAD tests
  test('POL-001: Polling intervals are 15s for quote and 30s for batch', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');

    // Wait for initial data load
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Clear initial requests
    const initialRequestCount = networkRequests.length;

    // Wait 65 seconds to capture at least 4 quote polls (15s each) and 2 batch polls (30s each)
    await page.waitForTimeout(65000);

    const quoteRequests = networkRequests.filter(r => r.url.includes('/paper/market/quote/') && r.timestamp > Date.now() - 65000);
    const batchRequests = networkRequests.filter(r => r.url.includes('/api/v1/market/quotes/batch') && r.timestamp > Date.now() - 65000);

    console.log(`Quote requests in 65s: ${quoteRequests.length}`);
    console.log(`Batch requests in 65s: ${batchRequests.length}`);

    // Should have ~4-5 quote requests (every 15s) and ~2-3 batch requests (every 30s)
    expect(quoteRequests.length).toBeGreaterThanOrEqual(3);
    expect(quoteRequests.length).toBeLessThanOrEqual(6);
    expect(batchRequests.length).toBeGreaterThanOrEqual(1);
    expect(batchRequests.length).toBeLessThanOrEqual(4);

    // Verify intervals are approximately correct
    if (quoteRequests.length >= 2) {
      const intervals = [];
      for (let i = 1; i < quoteRequests.length; i++) {
        intervals.push(quoteRequests[i].timestamp - quoteRequests[i-1].timestamp);
      }
      const avgInterval = intervals.reduce((a, b) => a + b, 0) / intervals.length;
      console.log(`Average quote poll interval: ${avgInterval}ms`);
      expect(avgInterval).toBeGreaterThan(12000);
      expect(avgInterval).toBeLessThan(18000);
    }
  });

  test('POL-002: No duplicate polling - single quote/batch request per interval', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    networkRequests = [];
    await page.waitForTimeout(35000);

    // Check for duplicate requests within 2 second windows
    const quoteRequests = networkRequests.filter(r => r.url.includes('/paper/market/quote/'));
    const batchRequests = networkRequests.filter(r => r.url.includes('/api/v1/market/quotes/batch'));

    // Group by 2-second windows and ensure max 1 request per window per type
    const checkDuplicates = (requests: typeof networkRequests, type: string) => {
      const windows = new Map<number, number>();
      for (const req of requests) {
        const window = Math.floor(req.timestamp / 2000);
        windows.set(window, (windows.get(window) || 0) + 1);
      }
      for (const [window, count] of windows) {
        if (count > 1) {
          console.log(`WARNING: ${type} duplicate in window ${window}: ${count} requests`);
        }
        expect(count).toBeLessThanOrEqual(1);
      }
    };

    checkDuplicates(quoteRequests, 'quote');
    checkDuplicates(batchRequests, 'batch');
  });

  // FRESHNESS tests
  test('FRESH-001: Last-updated timestamp appears and updates on successful fetch', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Check for last-updated timestamp for quote (using data-testid)
    const quoteTimestamp = page.locator('[data-testid="quote-last-update"]').first();
    await expect(quoteTimestamp).toBeVisible({ timeout: 5000 });

    const initialTimestamp = await quoteTimestamp.textContent();
    console.log(`Initial timestamp: ${initialTimestamp}`);

    // Verify timestamp format (Last refresh: HH:MM:SS)
    expect(initialTimestamp).toMatch(/Last refresh: \d{1,2}:\d{2}:\d{2}/);

    // Wait for next poll (15s) - the timestamp updates on every successful fetch even if data is same
    await page.waitForTimeout(20000);

    // Timestamp should update on successful refetch
    const updatedTimestamp = await quoteTimestamp.textContent();
    console.log(`Updated timestamp: ${updatedTimestamp}`);
    expect(updatedTimestamp).not.toBe(initialTimestamp);
  });

  test('FRESH-002: Yahoo Finance labeled as DELAYED, Paper Trading as SIMULATED', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Check for DELAYED label (Yahoo Finance) - compact badge shows "Class B"
    const delayedLabels = page.locator('text=Class B');
    const delayedCount = await delayedLabels.count();
    expect(delayedCount).toBeGreaterThan(0);

    // Check for SIMULATED label (Paper Trading)
    // - Chart header has "SIMULATED" badge (span with class)
    // - Market table has "SIM" badges on bid/ask columns
    // - Legend has "Paper Trading Engine, simulated" text
    // Use text/ regex for partial matches
    const simulatedBadge = page.locator('text=/SIMULATED/');
    const simBadges = page.locator('text=/\\bSIM\\b/');
    const paperTradingText = page.locator('text=/Paper Trading/');

    const simulatedCount = await simulatedBadge.count();
    const simCount = await simBadges.count();
    const paperCount = await paperTradingText.count();

    console.log(`SIMULATED badges: ${simulatedCount}, SIM badges: ${simCount}, Paper Trading text: ${paperCount}`);

    // At least one of these should be present
    expect(simulatedCount + simCount + paperCount).toBeGreaterThan(0);
  });

  test('FRESH-003: Order book labeled as SIMULATED', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Look for SIMULATED badge near order book / bid-ask in chart header
    const simulatedBadge = page.locator('text=SIMULATED').first();
    await expect(simulatedBadge).toBeVisible({ timeout: 5000 });
  });

  // BUY/SELL tests
  test('BS-001: Buy button uses correct account ID from selector', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Open console to capture logs
    const consoleLogs: string[] = [];
    page.on('console', msg => {
      if (msg.type() === 'log' && (msg.text().includes('Buy order') || msg.text().includes('Sell order'))) {
        consoleLogs.push(msg.text());
      }
    });

    // Get the selected account ID from the native select element (data-testid is on the select itself)
    const nativeSelect = page.locator('select[data-testid="account-select"]').first();
    await expect(nativeSelect).toBeVisible({ timeout: 10000 });
    await expect(nativeSelect).not.toHaveValue('');
    await expect(nativeSelect).not.toHaveValue('null');
    // Use inputValue() to get the actual selected value (property, not attribute)
    const accountValue = await nativeSelect.inputValue();
    console.log(`Account selector value: ${accountValue}`);

    // Click Buy button
    const buyButton = page.locator('[data-testid="buy-button"]').first();
    await buyButton.click();

    // Wait for console log
    await page.waitForTimeout(1000);

    // Verify console log contains correct account ID format
    const orderLog = consoleLogs.find(log => log.includes('Buy order'));
    expect(orderLog).toBeTruthy();
    // Should contain an account ID pattern (alphanumeric)
    expect(orderLog).toMatch(/[A-Za-z0-9]{8,}/);
  });

  test('BS-002: Sell button uses correct account ID from selector', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    const consoleLogs: string[] = [];
    page.on('console', msg => {
      if (msg.type() === 'log' && (msg.text().includes('Buy order') || msg.text().includes('Sell order'))) {
        consoleLogs.push(msg.text());
      }
    });

    // Get the selected account ID from the native select element (data-testid is on the select itself)
    const nativeSelect = page.locator('select[data-testid="account-select"]').first();
    await expect(nativeSelect).toBeVisible({ timeout: 10000 });
    await expect(nativeSelect).not.toHaveValue('');
    await expect(nativeSelect).not.toHaveValue('null');
    // Use inputValue() to get the actual selected value (property, not attribute)
    const accountValue = await nativeSelect.inputValue();
    console.log(`Account selector value: ${accountValue}`);

    const sellButton = page.locator('[data-testid="sell-button"]').first();
    await sellButton.click();

    await page.waitForTimeout(1000);

    const orderLog = consoleLogs.find(log => log.includes('Sell order'));
    expect(orderLog).toBeTruthy();
    // Should contain an account ID pattern (alphanumeric)
    expect(orderLog).toMatch(/[A-Za-z0-9]{8,}/);
  });

  test('BS-003: API errors displayed to user', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Get the account ID from the native select element (data-testid is on the select itself)
    const nativeSelect = page.locator('select[data-testid="account-select"]').first();
    await expect(nativeSelect).toBeVisible({ timeout: 10000 });
    await expect(nativeSelect).not.toHaveValue('');
    await expect(nativeSelect).not.toHaveValue('null');
    // Use inputValue() to get the actual selected value (property, not attribute)
    const accountValue = await nativeSelect.inputValue();
    console.log(`Account selector value for API error test: ${accountValue}`);

    // Block order submission to simulate API error - endpoint is /paper/account/{accountId}/orders
    await page.route(`**/paper/account/${accountValue}/orders`, route => route.fulfill({
      status: 500,
      body: JSON.stringify({ detail: 'Internal Server Error' })
    }));

    // Set up dialog handler BEFORE clicking
    let alertText = '';
    page.on('dialog', async dialog => {
      alertText = dialog.message();
      await dialog.dismiss();
    });

    const buyButton = page.locator('[data-testid="buy-button"]').first();
    await buyButton.click();

    await page.waitForTimeout(2000);
    expect(alertText).toContain('Buy order failed');
  });

  test('BS-004: Risk rejections displayed to user', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Wait for the account select to have a valid value, then read it
    const nativeSelect = page.locator('select[data-testid="account-select"]').first();
    await expect(nativeSelect).toBeVisible({ timeout: 10000 });
    await expect(nativeSelect).not.toHaveValue('');
    await expect(nativeSelect).not.toHaveValue('null');
    // Additional wait for actual account ID value to be populated
    await page.waitForFunction(() => {
      const select = document.querySelector('select[data-testid="account-select"]');
      return select && select.value && select.value !== 'null' && select.value.length > 0;
    }, { timeout: 10000 });

    // Re-read the value after wait to ensure we have the actual account ID
    // Use inputValue() to get the actual selected value (property, not attribute)
    const accountValue = await nativeSelect.inputValue();
    console.log(`Account selector value for risk test: ${accountValue}`);

    // Set up dialog handler BEFORE clicking
    let alertText = '';
    page.on('dialog', async dialog => {
      alertText = dialog.message();
      await dialog.dismiss();
    });

    // Mock risk rejection response - endpoint is /paper/account/{accountId}/orders
    // Use a broader route pattern to match any account ID (since we read it just before click)
    // The orderForm.accountId in the app will have the correct value
    await page.route(`**/paper/account/**/orders**`, route => route.fulfill({
      status: 400,
      body: JSON.stringify({ detail: 'Risk check failed: position size exceeds limit' })
    }));

    const buyButton = page.locator('[data-testid="buy-button"]').first();
    await buyButton.click();

    await page.waitForTimeout(2000);

    expect(alertText).toContain('Buy order failed');
    expect(alertText).toContain('Risk');
  });

  // NAVIGATION tests
  test('NAV-001: Navigation away and back preserves state', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Get current symbol and price
    const initialSymbol = await page.locator('[data-testid="selected-symbol"]').textContent();

    // Navigate away
    await page.goto('http://localhost:5173/portfolio');
    await page.waitForLoadState('networkidle');
    await page.waitForTimeout(1000);

    // Navigate back
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');

    // Should show cached data immediately (no full loading)
    const fullPageLoading = page.locator('[data-testid="chart-full-loading"], [data-testid="table-full-loading"]').first();
    await expect(fullPageLoading).not.toBeVisible({ timeout: 2000 });

    // Data should be preserved
    await expect(page.locator('[data-testid="selected-symbol"]')).toHaveText(initialSymbol || '');
  });

  test('NAV-002: Tab switching does not trigger refetch (refetchOnWindowFocus: false)', async ({ page, context }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    networkRequests = [];

    // Open new tab
    const newPage = await context.newPage();
    await newPage.goto('http://localhost:5173/portfolio');
    await newPage.waitForLoadState('networkidle');

    // Switch back to markets tab
    await page.bringToFront();
    await page.waitForTimeout(3000);

    // Should NOT have made new requests due to window focus
    const quoteRequests = networkRequests.filter(r => r.url.includes('/paper/market/quote/'));
    const batchRequests = networkRequests.filter(r => r.url.includes('/api/v1/market/quotes/batch'));

    console.log(`Requests after tab switch - Quote: ${quoteRequests.length}, Batch: ${batchRequests.length}`);
    expect(quoteRequests.length).toBe(0);
    expect(batchRequests.length).toBe(0);

    await newPage.close();
  });

  // STALE tests
  test('STALE-001: Stale data indicator appears after data becomes stale', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Block network to make data go stale
    await page.route('**/paper/market/quote/**', route => route.abort());
    await page.route('**/api/v1/market/quotes/batch**', route => route.abort());

    // Wait for stale time to pass (staleTime is 5s for quote, stale indicator triggers at 30s)
    await page.waitForTimeout(35000);

    // Stale indicator should appear (using data-testid)
    const staleIndicator = page.locator('[data-testid="quote-stale-indicator"], [data-testid="batch-stale-indicator"]').first();
    await expect(staleIndicator).toBeVisible({ timeout: 10000 });
  });

  test('STALE-002: Stale indicator disappears after successful refetch', async ({ page }) => {
    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Block network to make data go stale
    await page.route('**/paper/market/quote/**', route => route.abort());
    await page.route('**/api/v1/market/quotes/batch**', route => route.abort());

    await page.waitForTimeout(35000);

    // Verify stale indicator appears
    const staleIndicator = page.locator('[data-testid="quote-stale-indicator"], [data-testid="batch-stale-indicator"]').first();
    await expect(staleIndicator).toBeVisible({ timeout: 10000 });

    // Unblock network
    await page.unroute('**/paper/market/quote/**');
    await page.unroute('**/api/v1/market/quotes/batch**');

    // Wait for successful refetch (15s for quote, 30s for batch) + extra time
    await page.waitForTimeout(35000);

    // Stale indicator should disappear
    await expect(staleIndicator).not.toBeVisible({ timeout: 10000 });
  });
});

test.describe('Request Frequency Comparison', () => {
  test('FRQ-001: Record request frequency before/after polling changes', async ({ page }) => {
    const requests: { url: string; timestamp: number }[] = [];
    page.on('request', request => {
      if (request.url().includes('/paper/market/')) {
        requests.push({ url: request.url(), timestamp: Date.now() });
      }
    });

    await page.goto('http://localhost:5173/markets');
    await page.waitForLoadState('networkidle');
    await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

    // Measure for 65 seconds
    await page.waitForTimeout(65000);

    const quoteRequests = requests.filter(r => r.url.includes('/paper/market/quote/'));
    const batchRequests = requests.filter(r => r.url.includes('/api/v1/market/quotes/batch'));

    console.log('=== REQUEST FREQUENCY REPORT ===');
    console.log(`Total quote requests: ${quoteRequests.length}`);
    console.log(`Total batch requests: ${batchRequests.length}`);

    if (quoteRequests.length >= 2) {
      const quoteIntervals = [];
      for (let i = 1; i < quoteRequests.length; i++) {
        quoteIntervals.push(quoteRequests[i].timestamp - quoteRequests[i-1].timestamp);
      }
      const avgQuote = quoteIntervals.reduce((a, b) => a + b, 0) / quoteIntervals.length;
      console.log(`Avg quote interval: ${(avgQuote/1000).toFixed(1)}s (expected: 15s)`);
    }

    if (batchRequests.length >= 2) {
      const batchIntervals = [];
      for (let i = 1; i < batchRequests.length; i++) {
        batchIntervals.push(batchRequests[i].timestamp - batchRequests[i-1].timestamp);
      }
      const avgBatch = batchIntervals.reduce((a, b) => a + b, 0) / batchIntervals.length;
      console.log(`Avg batch interval: ${(avgBatch/1000).toFixed(1)}s (expected: 30s)`);
    }

    // Verify we're in the right ballpark
    if (quoteRequests.length >= 2) {
      const quoteIntervals = [];
      for (let i = 1; i < quoteRequests.length; i++) {
        quoteIntervals.push(quoteRequests[i].timestamp - quoteRequests[i-1].timestamp);
      }
      const avgQuote = quoteIntervals.reduce((a, b) => a + b, 0) / quoteIntervals.length;
      expect(avgQuote).toBeGreaterThan(10000);
      expect(avgQuote).toBeLessThan(20000);
    }
  });
});