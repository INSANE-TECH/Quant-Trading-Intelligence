import { test, expect } from '@playwright/test';

test('debug stale indicator 3', async ({ page }) => {
  await page.goto('http://localhost:5173/markets');
  await page.waitForLoadState('networkidle');
  await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

  // Block network to make data go stale
  await page.route('**/paper/market/quote/**', route => route.abort());
  await page.route('**/api/v1/market/quotes/batch**', route => route.abort());

  // Wait for stale time to pass
  await page.waitForTimeout(35000);

  // Check if the stale indicator exists in DOM at all
  const count = await page.locator('[data-testid="quote-stale-indicator"]').count();
  console.log('quote-stale-indicator count:', count);

  // Check batch stale indicator
  const batchCount = await page.locator('[data-testid="batch-stale-indicator"]').count();
  console.log('batch-stale-indicator count:', batchCount);

  // Check isQuoteStale value
  const isQuoteStaleValue = await page.evaluate(() => {
    // Try to find the React component and check its state
    const elements = document.querySelectorAll('[data-testid="quote-stale-indicator"]');
    return elements.length;
  });
  console.log('isQuoteStale DOM elements:', isQuoteStaleValue);
});
