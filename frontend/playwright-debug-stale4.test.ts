import { test, expect } from '@playwright/test';

test('debug stale indicator 4', async ({ page }) => {
  await page.goto('http://localhost:5173/markets');
  await page.waitForLoadState('networkidle');
  await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

  // Block network to make data go stale
  await page.route('**/paper/market/quote/**', route => route.abort());
  await page.route('**/api/v1/market/quotes/batch**', route => route.abort());

  // Wait for stale time to pass
  await page.waitForTimeout(35000);

  // Get all elements with the stale indicator's class name to understand the structure
  const elements = await page.locator('[data-testid="quote-stale-indicator"]').first().evaluate(el => {
    const result = [];
    let current = el;
    let depth = 0;
    while (current && current !== document.body && depth < 15) {
      const style = window.getComputedStyle(current);
      result.push({
        depth,
        tag: current.tagName,
        className: current.className,
        id: current.id,
        display: style.display,
        visibility: style.visibility,
        opacity: style.opacity,
        position: style.position,
      });
      current = current.parentElement;
      depth++;
    }
    return result;
  });
  console.log('parent chain:', JSON.stringify(elements, null, 2));
});
