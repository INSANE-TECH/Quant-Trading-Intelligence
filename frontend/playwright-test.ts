import { test, expect } from '@playwright/test';

test('check for purple screen and console errors', async ({ page }) => {
  const errors: string[] = [];
  const warnings: string[] = [];

  page.on('console', msg => {
    if (msg.type() === 'error') {
      errors.push(msg.text());
    } else if (msg.type() === 'warning') {
      warnings.push(msg.text());
    }
  });

  page.on('pageerror', error => {
    errors.push(error.message);
  });

  await page.goto('http://localhost:5173');

  // Wait for page to load and potential errors to appear
  await page.waitForTimeout(5000);

  // Check for purple error screen (React error boundary)
  const errorBoundary = page.locator('#root > div:has-text("Error")');
  const isPurpleScreen = await errorBoundary.count() > 0;

  console.log('=== CONSOLE ERRORS ===');
  errors.forEach(e => console.log('ERROR:', e));

  console.log('=== CONSOLE WARNINGS ===');
  warnings.forEach(w => console.log('WARNING:', w));

  console.log('=== PURPLE SCREEN DETECTED ===', isPurpleScreen);

  // Take screenshot
  await page.screenshot({ path: 'screenshot.png', fullPage: true });
  console.log('Screenshot saved');

  // Also check the body content
  const bodyText = await page.locator('body').textContent();
  console.log('=== BODY TEXT (first 2000 chars) ===');
  console.log(bodyText?.substring(0, 2000));

  // Check if App component mounted
  const rootContent = await page.locator('#root').innerHTML();
  console.log('=== ROOT INNER HTML (first 3000 chars) ===');
  console.log(rootContent.substring(0, 3000));
});