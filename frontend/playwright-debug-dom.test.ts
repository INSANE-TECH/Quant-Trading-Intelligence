import { test, expect } from '@playwright/test';

test('Debug: Check DOM for SIMULATED/SIM text', async ({ page }) => {
  await page.goto('http://localhost:5173/markets');
  await page.waitForLoadState('networkidle');
  await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

  // Wait a bit more for table to render
  await page.waitForTimeout(3000);

  // Get full page text
  const bodyText = await page.locator('body').textContent();

  // Search for SIMULATED/SIM
  console.log('=== SEARCHING FOR SIMULATED ===');
  const simulatedMatches = bodyText?.match(/SIMULATED/gi) || [];
  console.log(`SIMULATED matches: ${simulatedMatches.length}`);

  console.log('=== SEARCHING FOR SIM ===');
  const simMatches = bodyText?.match(/SIM/gi) || [];
  console.log(`SIM matches: ${simMatches.length}`);

  console.log('=== SEARCHING FOR Paper Trading ===');
  const paperMatches = bodyText?.match(/Paper Trading/gi) || [];
  console.log(`Paper Trading matches: ${paperMatches.length}`);

  console.log('=== SEARCHING FOR Class B ===');
  const classBMatches = bodyText?.match(/Class B/gi) || [];
  console.log(`Class B matches: ${classBMatches.length}`);

  console.log('=== SEARCHING FOR Class C ===');
  const classCMatches = bodyText?.match(/Class C/gi) || [];
  console.log(`Class C matches: ${classCMatches.length}`);

  // Also check the table specifically
  const tableText = await page.locator('table').last().textContent();
  console.log('=== TABLE TEXT (first 2000 chars) ===');
  console.log(tableText?.substring(0, 2000));

  // Check chart header
  const chartHeaderText = await page.locator('[class*="border-b"]').first().textContent();
  console.log('=== CHART HEADER TEXT ===');
  console.log(chartHeaderText?.substring(0, 500));

  // Check account select
  const accountSelect = page.locator('[data-testid="account-select"]').first();
  const accountValue = await accountSelect.getAttribute('value');
  console.log('=== ACCOUNT SELECT VALUE ===');
  console.log(accountValue);

  // Get all option values
  const options = await page.locator('[data-testid="account-select"] option').all();
  for (const opt of options) {
    const val = await opt.getAttribute('value');
    const text = await opt.textContent();
    console.log(`Option: value="${val}" text="${text}"`);
  }

  // Test the locator used in the failing test
  const simulatedLabels = page.locator('text=SIMULATED, text=SIM, text=Paper Trading');
  const simulatedCount = await simulatedLabels.count();
  console.log(`=== LOCATOR COUNT (text=SIMULATED, text=SIM, text=Paper Trading): ${simulatedCount} ===`);

  // Also check with different selectors
  const simulatedByTestId = page.locator('[data-testid*="SIM"], [data-testid*="sim"]');
  console.log(`=== LOCATOR COUNT (data-testid*="SIM"): ${await simulatedByTestId.count()} ===`);
});