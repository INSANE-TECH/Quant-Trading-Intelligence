import { test, expect } from '@playwright/test';

test('Debug: Check DOM for SIMULATED/SIM text - Part 2', async ({ page }) => {
  await page.goto('http://localhost:5173/markets');
  await page.waitForLoadState('networkidle');
  await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

  // Wait a bit more for table to render
  await page.waitForTimeout(3000);

  // Use text/regex matching
  const simulatedRegex = page.locator('text=/SIMULATED/');
  console.log(`=== LOCATOR COUNT (text=/SIMULATED/): ${await simulatedRegex.count()} ===`);

  const simRegex = page.locator('text=/\\bSIM\\b/');
  console.log(`=== LOCATOR COUNT (text=/\\bSIM\\b/): ${await simRegex.count()} ===`);

  // Check for elements containing SIM in bid/ask columns
  const bidAskCells = page.locator('td').filter({ hasText: 'SIM' });
  console.log(`=== Table cells containing SIM: ${await bidAskCells.count()} ===`);

  // Check the SIMULATED badge in chart header
  const simulatedBadge = page.locator('span:has-text("SIMULATED")');
  console.log(`=== SIMULATED badge spans: ${await simulatedBadge.count()} ===`);

  // Check DataSourceBadge components with Class C
  const classCBadges = page.locator('text=Class C');
  console.log(`=== Class C badges: ${await classCBadges.count()} ===`);

  // Check order form warning
  const orderFormWarning = page.locator('text="Order book prices are SIMULATED"');
  console.log(`=== Order form warning: ${await orderFormWarning.count()} ===`);

  // Check legend
  const legendText = page.locator('text="Paper Trading Engine, simulated"');
  console.log(`=== Legend text: ${await legendText.count()} ===`);

  // Try getting elements by their actual structure
  const chartHeader = page.locator('[class*="border-b"]').nth(1); // Second border-b should be chart header
  const chartHeaderText = await chartHeader.textContent();
  console.log('=== CHART HEADER (2nd border-b) TEXT ===');
  console.log(chartHeaderText?.substring(0, 500));

  // Check if account is auto-selected
  const accountSelect = page.locator('[data-testid="account-select"]').first();
  // Try selecting the first actual account
  await accountSelect.selectOption({ index: 1 });
  await page.waitForTimeout(500);
  const accountValue = await accountSelect.getAttribute('value');
  console.log('=== ACCOUNT SELECT VALUE AFTER SELECT ===');
  console.log(accountValue);
});