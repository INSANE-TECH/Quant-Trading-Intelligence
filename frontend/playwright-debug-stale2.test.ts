import { test, expect } from '@playwright/test';

test('debug stale indicator 2', async ({ page }) => {
  await page.goto('http://localhost:5173/markets');
  await page.waitForLoadState('networkidle');
  await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

  // Check viewport
  const viewport = page.viewportSize();
  console.log('viewport:', viewport);

  // Check media query
  const mediaQueryResult = await page.evaluate(() => {
    return window.matchMedia('(min-width: 640px)').matches;
  });
  console.log('matches sm breakpoint (640px):', mediaQueryResult);

  // Check all parent elements up to body
  const elements = await page.locator('[data-testid="quote-stale-indicator"]').first().evaluate(el => {
    const result = [];
    let current = el;
    while (current && current !== document.body) {
      const style = window.getComputedStyle(current);
      result.push({
        tag: current.tagName,
        className: current.className,
        display: style.display,
        visibility: style.visibility,
      });
      current = current.parentElement;
    }
    return result;
  });
  console.log('parent chain:', JSON.stringify(elements, null, 2));
});
