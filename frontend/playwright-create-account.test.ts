import { test, expect } from '@playwright/test';

test('Create New Account modal opens from TopNav', async ({ page }) => {
  const errors: string[] = [];

  page.on('console', msg => {
    if (msg.type() === 'error') {
      // Ignore CORS and network errors from backend not running
      const text = msg.text();
      if (!text.includes('CORS') && !text.includes('net::ERR_FAILED') && !text.includes('404')) {
        errors.push(text);
      }
    }
  });

  page.on('pageerror', error => {
    errors.push(error.message);
  });

  await page.goto('http://localhost:5173');

  // Wait for page to load
  await page.waitForTimeout(3000);

  // Click the account dropdown button in TopNav
  const accountDropdownButton = page.locator('button[aria-label="Select account"]').first();
  await expect(accountDropdownButton).toBeVisible();
  await accountDropdownButton.click();

  // Wait for dropdown to fully open and be stable
  await page.waitForTimeout(1000);

  // Click "Create New Account" button in dropdown - use evaluate to click directly
  const createAccountButton = page.locator('button:has-text("Create New Account")').first();
  await expect(createAccountButton).toBeVisible();

  // Use evaluate to click directly since the dropdown may be positioned outside viewport
  await createAccountButton.evaluate((el: HTMLElement) => el.click());

  // Wait for modal to appear
  await page.waitForTimeout(500);

  // Verify modal is visible
  const modal = page.locator('div[role="dialog"], .fixed.inset-0.z-50').first();
  await expect(modal).toBeVisible();

  // Verify modal title
  const modalTitle = page.locator('text=Create Paper Trading Account').first();
  await expect(modalTitle).toBeVisible();

  // Verify form fields are present
  await expect(page.locator('label:has-text("Account Name")')).toBeVisible();
  await expect(page.locator('label:has-text("Currency")')).toBeVisible();
  await expect(page.locator('label:has-text("Leverage")')).toBeVisible();
  await expect(page.locator('label:has-text("Initial Capital")')).toBeVisible();

  // Test closing modal with X button
  const closeButton = page.locator('button[aria-label="Close modal"]').first();
  await expect(closeButton).toBeVisible();
  await closeButton.click();

  // Wait for modal to close
  await page.waitForTimeout(500);

  // Verify modal is closed
  await expect(modal).not.toBeVisible();

  console.log('=== CONSOLE ERRORS ===');
  errors.forEach(e => console.log('ERROR:', e));

  expect(errors.length).toBe(0);
});

test('Create New Account modal works from Paper Trading page button', async ({ page }) => {
  const errors: string[] = [];

  page.on('console', msg => {
    if (msg.type() === 'error') {
      // Ignore CORS and network errors from backend not running
      const text = msg.text();
      if (!text.includes('CORS') && !text.includes('net::ERR_FAILED') && !text.includes('404')) {
        errors.push(text);
      }
    }
  });

  page.on('pageerror', error => {
    errors.push(error.message);
  });

  await page.goto('http://localhost:5173/paper-trading');

  // Wait for page to load
  await page.waitForTimeout(3000);

  // Click "New Account" button in Paper Trading page header
  const newAccountButton = page.locator('button:has-text("New Account")').first();
  await expect(newAccountButton).toBeVisible();
  await newAccountButton.click();

  // Wait for modal to appear
  await page.waitForTimeout(500);

  // Verify modal is visible (Paper Trading page has its own local modal)
  const modal = page.locator('.fixed.inset-0.z-50').first();
  await expect(modal).toBeVisible();

  // Verify modal title
  const modalTitle = page.locator('text=Create Paper Trading Account').first();
  await expect(modalTitle).toBeVisible();

  // Close modal
  const closeButton = page.locator('button:has-text("Cancel")').first();
  await expect(closeButton).toBeVisible();
  await closeButton.click();

  await page.waitForTimeout(500);
  await expect(modal).not.toBeVisible();

  console.log('=== CONSOLE ERRORS ===');
  errors.forEach(e => console.log('ERROR:', e));

  expect(errors.length).toBe(0);
});