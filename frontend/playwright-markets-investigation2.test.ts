/** Markets Page Investigation - Network & Loading Analysis (with proper network capture) */

import { test, expect } from '@playwright/test';

const BASE_URL = 'http://localhost:5173';

test('Markets page - Network & Loading Investigation', async ({ page }) => {
  // Track all network requests - set up listeners BEFORE navigation
  const allRequests: Array<{ url: string; method: string; status: number; timing: number; startTime: number }> = [];

  // Track request start times
  const requestStartTimes = new Map<string, number>();

  page.on('request', request => {
    requestStartTimes.set(request.url(), Date.now());
  });

  page.on('response', response => {
    const request = response.request();
    const startTime = requestStartTimes.get(request.url()) || Date.now();
    allRequests.push({
      url: request.url(),
      method: request.method(),
      status: response.status(),
      timing: Date.now() - startTime,
      startTime: startTime,
    });
    requestStartTimes.delete(request.url());
  });

  page.on('requestfailed', request => {
    const startTime = requestStartTimes.get(request.url()) || Date.now();
    allRequests.push({
      url: request.url(),
      method: request.method(),
      status: 0,
      timing: Date.now() - startTime,
      startTime: startTime,
    });
    requestStartTimes.delete(request.url());
  });

  console.log('=== NAVIGATING TO MARKETS PAGE ===');
  await page.goto(`${BASE_URL}/markets`, { waitUntil: 'networkidle', timeout: 60000 });

  // Wait for React to hydrate and initial queries to fire
  await page.waitForTimeout(5000);

  console.log('\n=== ALL NETWORK REQUESTS ===');
  allRequests.forEach(r => {
    console.log(`${r.method} ${r.url} - ${r.status} (${r.timing}ms)`);
  });

  // Check for 404s specifically
  const notFoundRequests = allRequests.filter(r => r.status === 404);
  console.log('\n=== 404 REQUESTS ===');
  notFoundRequests.forEach(r => {
    console.log(`${r.method} ${r.url} - ${r.status}`);
  });

  // Check for market data API calls
  const marketRequests = allRequests.filter(r =>
    r.url.includes('/market/') ||
    r.url.includes('/paper/market/') ||
    r.url.includes('/api/v1/market/')
  );
  console.log('\n=== MARKET DATA API REQUESTS ===');
  marketRequests.forEach(r => {
    console.log(`${r.method} ${r.url} - ${r.status} (${r.timing}ms)`);
  });

  // Check for repeated requests (same URL called multiple times)
  const urlCounts: Record<string, number> = {};
  allRequests.forEach(r => {
    urlCounts[r.url] = (urlCounts[r.url] || 0) + 1;
  });

  console.log('\n=== REPEATED REQUESTS (called >1 time) ===');
  Object.entries(urlCounts)
    .filter(([_, count]) => count > 1)
    .sort((a, b) => b[1] - a[1])
    .forEach(([url, count]) => {
      console.log(`${count}x ${url}`);
    });

  // Take screenshot for visual verification
  await page.screenshot({ path: 'markets-investigation.png', fullPage: true });

  // Check if data is visible on page (not loading)
  const loadingIndicator = page.locator('text=Loading market data');
  const isLoading = await loadingIndicator.isVisible();
  console.log(`\n=== PAGE STATE AFTER INITIAL LOAD ===`);
  console.log(`Loading indicator visible: ${isLoading}`);

  // Check if market table has data
  const tableRows = page.locator('table tbody tr');
  const rowCount = await tableRows.count();
  console.log(`Market table rows: ${rowCount}`);

  // Verify data content
  if (rowCount > 0) {
    const firstRow = tableRows.first();
    const rowText = await firstRow.textContent();
    console.log(`First row data: ${rowText?.substring(0, 200)}`);
  }

  // Check quote data for selected symbol - use the specific data-testid in Markets page chart header
  const selectedSymbol = page.locator('[data-testid="selected-symbol"]');
  const symbolText = await selectedSymbol.textContent();
  console.log(`Selected symbol: ${symbolText}`);

  // Now wait longer to observe refresh cycles
  console.log('\n=== WAITING 30 SECONDS TO OBSERVE REFRESH CYCLES ===');
  const startTime = Date.now();
  await page.waitForTimeout(30000);

  // Check requests during the 30 second window
  const recentRequests = allRequests.filter(r => r.startTime > startTime);
  console.log(`\n=== NEW REQUESTS DURING 30s WINDOW (${recentRequests.length} total) ===`);
  recentRequests.forEach(r => {
    console.log(`${r.method} ${r.url} - ${r.status} (${r.timing}ms)`);
  });

  // Count market data requests in the window
  const recentMarketRequests = recentRequests.filter(r =>
    r.url.includes('/market/') ||
    r.url.includes('/paper/market/') ||
    r.url.includes('/api/v1/market/')
  );
  console.log('\n=== MARKET DATA REQUESTS DURING 30s WINDOW ===');
  recentMarketRequests.forEach(r => {
    console.log(`${r.method} ${r.url} - ${r.status} (${r.timing}ms)`);
  });

  // Group by endpoint
  const byEndpoint: Record<string, number> = {};
  recentMarketRequests.forEach(r => {
    const endpoint = r.url.split('?')[0];
    byEndpoint[endpoint] = (byEndpoint[endpoint] || 0) + 1;
  });

  console.log('\n=== REQUESTS BY ENDPOINT (30s window) ===');
  Object.entries(byEndpoint)
    .sort((a, b) => b[1] - a[1])
    .forEach(([endpoint, count]) => {
      console.log(`${count}x ${endpoint}`);
    });
});

test('Markets page - Symbol Selection & Chart Data', async ({ page }) => {
  const allRequests: Array<{ url: string; method: string; status: number; startTime: number }> = [];

  const requestStartTimes = new Map<string, number>();

  page.on('request', request => {
    requestStartTimes.set(request.url(), Date.now());
  });

  page.on('response', response => {
    const request = response.request();
    const startTime = requestStartTimes.get(request.url()) || Date.now();
    allRequests.push({
      url: request.url(),
      method: request.method(),
      status: response.status(),
      startTime: startTime,
    });
    requestStartTimes.delete(request.url());
  });

  await page.goto(`${BASE_URL}/markets`, { waitUntil: 'networkidle', timeout: 60000 });
  await page.waitForTimeout(5000);

  // Get the initial symbol - use the data-testid
  const symbolElement = page.locator('[data-testid="selected-symbol"]');
  const initialSymbol = await symbolElement.textContent();
  console.log(`Initial symbol: ${initialSymbol}`);

  // Click on a different symbol in the market table
  const firstRow = page.locator('table tbody tr').first();
  await firstRow.click();
  await page.waitForTimeout(2000);

  const newSymbol = await symbolElement.textContent();
  console.log(`After clicking first row: ${newSymbol}`);

  // Check if historical data was fetched
  const historyRequests = allRequests.filter(r => r.url.includes('/historical/'));
  console.log('\n=== HISTORICAL DATA REQUESTS ===');
  historyRequests.forEach(r => {
    console.log(`${r.method} ${r.url} - ${r.status}`);
  });

  // Click another symbol
  const secondRow = page.locator('table tbody tr').nth(1);
  await secondRow.click();
  await page.waitForTimeout(2000);

  const thirdSymbol = await symbolElement.textContent();
  console.log(`After clicking second row: ${thirdSymbol}`);

  const moreHistoryRequests = allRequests.filter(r => r.url.includes('/historical/'));
  console.log(`\nTotal historical requests: ${moreHistoryRequests.length}`);
});