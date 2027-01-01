import { test, expect } from '@playwright/test';

test('Debug: Check account select DOM structure', async ({ page }) => {
  await page.goto('http://localhost:5173/markets');
  await page.waitForLoadState('networkidle');
  await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

  await page.waitForTimeout(3000);

  // Check the Select component structure
  const accountSelect = page.locator('[data-testid="account-select"]').first();

  // Get the HTML of the wrapper
  const wrapperHtml = await accountSelect.innerHTML();
  console.log('=== WRAPPER HTML ===');
  console.log(wrapperHtml);

  // Try to find select anywhere in the page
  const allSelects = page.locator('select');
  console.log(`=== Total selects on page: ${await allSelects.count()} ===`);

  for (let i = 0; i < await allSelects.count(); i++) {
    const select = allSelects.nth(i);
    const val = await select.getAttribute('value');
    console.log(`Select ${i}: value="${val}"`);
  }
});