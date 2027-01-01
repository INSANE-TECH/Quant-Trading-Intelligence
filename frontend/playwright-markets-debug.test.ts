import { test, expect } from '@playwright/test';

test.describe('Markets Page - Network & Loading Debug', () => {
  test('observe network requests and loading behavior', async ({ page }) => {
    const networkRequests: any[] = [];

    page.on('request', request => {
      networkRequests.push({
        url: request.url(),
        method: request.method(),
        timestamp: Date.now(),
        resourceType: request.resourceType(),
      });
    });

    // Navigate to markets page
    await page.goto('http://localhost:5173/markets', { waitUntil: 'domcontentloaded', timeout: 30000 });

    // Wait for initial load
    await page.waitForTimeout(3000);

    // Log initial requests
    console.log('=== INITIAL LOAD REQUESTS ===');
    networkRequests.forEach((req, i) => {
      console.log(`${i}: ${req.method} ${req.url} (${req.resourceType})`);
    });

    // Wait longer to observe repeated loading
    console.log('\n=== WAITING 15 SECONDS TO OBSERVE REPEATED LOADING ===');
    await page.waitForTimeout(15000);

    console.log('\n=== ALL REQUESTS AFTER 15 SECONDS ===');
    networkRequests.forEach((req, i) => {
      console.log(`${i}: ${req.method} ${req.url} (${req.resourceType})`);
    });

    console.log('\n=== QUOTE REQUESTS (should be every 2 seconds) ===');
    const quoteRequests = networkRequests.filter(r => r.url.includes('/paper/market/quote/'));
    quoteRequests.forEach((req, i) => {
      console.log(`${i}: ${req.method} ${req.url} at ${req.timestamp}`);
    });

    // Check for full page reloads (document requests)
    const docRequests = networkRequests.filter(r => r.resourceType === 'document');
    console.log('\n=== DOCUMENT REQUESTS (page reloads) ===');
    docRequests.forEach((req, i) => {
      console.log(`${i}: ${req.method} ${req.url} at ${req.timestamp}`);
    });

    // Check page state
    const title = await page.title();
    console.log('\n=== PAGE TITLE ===');
    console.log(title);

    // Take screenshot
    await page.screenshot({ path: 'markets-page-debug.png', fullPage: true });
    console.log('\nScreenshot saved as markets-page-debug.png');
  });

  test('check React Query behavior via devtools', async ({ page }) => {
    await page.goto('http://localhost:5173/markets', { waitUntil: 'networkidle', timeout: 30000 });

    // Wait for initial load
    await page.waitForTimeout(3000);

    // Check if React Query Devtools is available and inspect query states
    const queryState = await page.evaluate(() => {
      // Try to access React Query cache
      const root = document.querySelector('#root');
      if (!root) return { error: 'No root element' };

      // Try to find React Query provider
      const reactQueryDevtools = (window as any).__REACT_QUERY_DEVTOOLS__;
      if (reactQueryDevtools) {
        return { devtoolsAvailable: true };
      }

      // Check for queryClient on window
      const queryClient = (window as any).queryClient;
      if (queryClient) {
        const queries = queryClient.getQueryCache().getAll();
        return {
          devtoolsAvailable: false,
          queryCount: queries.length,
          queries: queries.map(q => ({
            queryKey: q.queryKey,
            state: q.state,
            isLoading: q.state?.isLoading,
            isFetching: q.state?.isFetching,
            status: q.state?.status,
            dataUpdatedAt: q.state?.dataUpdatedAt,
            fetchStatus: q.state?.fetchStatus,
          }))
        };
      }

      return { error: 'No queryClient found' };
    });

    console.log('Query State:', JSON.stringify(queryState, null, 2));
  });
});