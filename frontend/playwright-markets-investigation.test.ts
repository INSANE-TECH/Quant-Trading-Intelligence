/** Markets Page Investigation - Network & Loading Analysis */

import { test, expect } from '@playwright/test';

const BASE_URL = 'http://localhost:5173';

test('Markets page - Network & Loading Investigation', async ({ page }) => {
  // Track all network requests
  const requests: Array<{ url: string; method: string; status: number; timing: number }> = [];
  const responses: Array<{ url: string; status: number; fromCache: boolean }> = [];

  page.on('request', request => {
    const startTime = Date.now();
    request.on('response', response => {
      requests.push({
        url: request.url(),
        method: request.method(),
        status: response.status(),
        timing: Date.now() - startTime,
      });
    });
  });

  page.on('response', response => {
    responses.push({
      url: response.url(),
      status: response.status(),
      fromCache: response.fromCache ? response.fromCache() : false,
    });
  });

  console.log('=== NAVIGATING TO MARKETS PAGE ===');
  await page.goto(`${BASE_URL}/markets`, { waitUntil: 'networkidle', timeout: 60000 });

  // Wait for initial load
  await page.waitForTimeout(3000);

  console.log('\n=== INITIAL NETWORK REQUESTS ===');
  requests.forEach(r => {
    console.log(`${r.method} ${r.url} - ${r.status} (${r.timing}ms)`);
  });

  // Check for 404s specifically
  const notFoundRequests = requests.filter(r => r.status === 404);
  console.log('\n=== 404 REQUESTS ===');
  notFoundRequests.forEach(r => {
    console.log(`${r.method} ${r.url} - ${r.status}`);
  });

  // Check for market data API calls
  const marketRequests = requests.filter(r => r.url.includes('/market/') || r.url.includes('/paper/market/'));
  console.log('\n=== MARKET DATA API REQUESTS ===');
  marketRequests.forEach(r => {
    console.log(`${r.method} ${r.url} - ${r.status} (${r.timing}ms)`);
  });

  // Check for repeated requests (same URL called multiple times)
  const urlCounts: Record<string, number> = {};
  requests.forEach(r => {
    urlCounts[r.url] = (urlCounts[r.url] || 0) + 1;
  });

  console.log('\n=== REPEATED REQUESTS (called >1 time) ===');
  Object.entries(urlCounts)
    .filter(([_, count]) => count > 1)
    .sort((a, b) => b[1] - a[1])
    .forEach(([url, count]) => {
      console.log(`${count}x ${url}`);
    });

  // Now wait longer to observe refresh cycles
  console.log('\n=== WAITING 20 SECONDS TO OBSERVE REFRESH CYCLES ===');
  await page.waitForTimeout(20000);

  // Check requests during the 20 second window
  const recentRequests = requests.filter(r => r.timing > 3000); // After initial 3s
  console.log('\n=== REQUESTS DURING 20s WINDOW ===');
  recentRequests.forEach(r => {
    console.log(`${r.method} ${r.url} - ${r.status} (${r.timing}ms)`);
  });

  // Count market data requests in the window
  const recentMarketRequests = recentRequests.filter(r =>
    r.url.includes('/market/') || r.url.includes('/paper/market/')
  );
  console.log('\n=== MARKET DATA REQUESTS DURING 20s WINDOW ===');
  recentMarketRequests.forEach(r => {
    console.log(`${r.method} ${r.url} - ${r.status} (${r.timing}ms)`);
  });

  // Take screenshot for visual verification
  await page.screenshot({ path: 'markets-investigation.png', fullPage: true });

  // Check if data is visible on page (not loading)
  const loadingIndicator = page.locator('text=Loading market data');
  const isLoading = await loadingIndicator.isVisible();
  console.log(`\n=== PAGE STATE AFTER 20s ===`);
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

  // Check quote data for selected symbol
  const selectedSymbol = page.locator('.text-lg.font-bold.text-text-primary').first();
  const symbolText = await selectedSymbol.textContent();
  console.log(`Selected symbol: ${symbolText}`);
});

test('Markets page - Detailed Refresh Cycle Analysis', async ({ page }) => {
  const marketRequests: Array<{ url: string; timestamp: number; status: number }> = [];

  page.on('request', request => {
    if (request.url().includes('/market/') || request.url().includes('/paper/market/')) {
      request.on('response', response => {
        marketRequests.push({
          url: request.url(),
          timestamp: Date.now(),
          status: response.status(),
        });
      });
    }
  });

  await page.goto(`${BASE_URL}/markets`, { waitUntil: 'networkidle', timeout: 60000 });
  await page.waitForTimeout(5000);

  const startTime = Date.now();
  console.log('\n=== MONITORING MARKET DATA REQUESTS FOR 30 SECONDS ===');

  // Monitor for 30 seconds
  await page.waitForTimeout(30000);

  console.log(`\nTotal market data requests captured: ${marketRequests.length}`);
  console.log(`Monitoring duration: ${(Date.now() - startTime) / 1000}s`);

  // Group by endpoint
  const byEndpoint: Record<string, number> = {};
  marketRequests.forEach(r => {
    const endpoint = r.url.split('?')[0];
    byEndpoint[endpoint] = (byEndpoint[endpoint] || 0) + 1;
  });

  console.log('\n=== REQUESTS BY ENDPOINT ===');
  Object.entries(byEndpoint)
    .sort((a, b) => b[1] - a[1])
    .forEach(([endpoint, count]) => {
      console.log(`${count}x ${endpoint}`);
    });

  // Show timeline
  console.log('\n=== REQUEST TIMELINE ===');
  marketRequests.forEach((r, i) => {
    const elapsed = (r.timestamp - startTime) / 1000;
    console.log(`  ${i + 1}. ${elapsed.toFixed(1)}s - ${r.url.split('?')[0]} - ${r.status}`);
  });

  // Check intervals between same endpoint calls
  const endpointTimestamps: Record<string, number[]> = {};
  marketRequests.forEach(r => {
    const endpoint = r.url.split('?')[0];
    if (!endpointTimestamps[endpoint]) endpointTimestamps[endpoint] = [];
    endpointTimestamps[endpoint].push(r.timestamp);
  });

  console.log('\n=== INTERVALS BETWEEN CALLS (seconds) ===');
  Object.entries(endpointTimestamps).forEach(([endpoint, timestamps]) => {
    if (timestamps.length > 1) {
      console.log(`\n${endpoint}:`);
      for (let i = 1; i < timestamps.length; i++) {
        const interval = (timestamps[i] - timestamps[i - 1]) / 1000;
        console.log(`  Call ${i}: +${interval.toFixed(1)}s since previous`);
      }
    }
  });
});