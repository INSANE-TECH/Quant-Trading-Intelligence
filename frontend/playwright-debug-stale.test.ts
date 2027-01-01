import { test, expect } from '@playwright/test';

test('debug stale indicator', async ({ page }) => {
  await page.goto('http://localhost:5173/markets');
  await page.waitForLoadState('networkidle');
  await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

  // Block network to make data go stale
  await page.route('**/paper/market/quote/**', route => route.abort());
  await page.route('**/api/v1/market/quotes/batch**', route => route.abort());

  // Wait for stale time to pass
  await page.waitForTimeout(35000);

  // Check the stale indicator
  const staleIndicator = page.locator('[data-testid="quote-stale-indicator"]').first();
  const isVisible = await staleIndicator.isVisible();
  console.log('isVisible:', isVisible);

  const computedStyle = await staleIndicator.evaluate(el => {
    const style = window.getComputedStyle(el);
    return {
      visibility: style.visibility,
      display: style.display,
      opacity: style.opacity,
      position: style.position,
      zIndex: style.zIndex,
      parentVisibility: window.getComputedStyle(el.parentElement).visibility,
      parentDisplay: window.getComputedStyle(el.parentElement).display,
      parentOpacity: window.getComputedStyle(el.parentElement).opacity,
      boundingRect: el.getBoundingClientRect(),
      parentBoundingRect: el.parentElement.getBoundingClientRect(),
    };
  });
  console.log('computedStyle:', JSON.stringify(computedStyle, null, 2));
});
