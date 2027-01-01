import { test, expect } from '@playwright/test';

test.describe('Purple Screen Check - Extended', () => {
  test('navigate all pages and check for purple screen over 60 seconds', async ({ page }) => {
    const errors: string[] = [];
    const warnings: string[] = [];
    const networkErrors: string[] = [];

    page.on('console', msg => {
      if (msg.type() === 'error') {
        errors.push(`[${msg.type()}] ${msg.text()}`);
      } else if (msg.type() === 'warning') {
        warnings.push(`[${msg.type()}] ${msg.text()}`);
      }
    });

    page.on('pageerror', error => {
      errors.push(`[pageerror] ${error.message}`);
    });

    page.on('requestfailed', request => {
      networkErrors.push(`[requestfailed] ${request.url()} - ${request.failure()?.errorText}`);
    });

    const pages = [
      { path: '/', name: 'Overview' },
      { path: '/markets', name: 'Markets' },
      { path: '/watchlist', name: 'Watchlist' },
      { path: '/predictions', name: 'Predictions' },
      { path: '/strategies', name: 'Strategies' },
      { path: '/backtesting', name: 'Backtesting' },
      { path: '/portfolio', name: 'Portfolio' },
      { path: '/risk-management', name: 'RiskManagement' },
      { path: '/paper-trading', name: 'PaperTrading' },
      { path: '/settings', name: 'Settings' },
    ];

    for (const p of pages) {
      console.log(`\n=== NAVIGATING TO ${p.name} (${p.path}) ===`);
      await page.goto(`http://localhost:5173${p.path}`, { waitUntil: 'domcontentloaded', timeout: 30000 });
      await page.waitForTimeout(2000);
      
      // Check for error boundary
      const errorBoundary = page.locator('#root > div:has-text("Error"), [role="alert"]:has-text("Error"), .error-boundary');
      const isErrorScreen = await errorBoundary.count() > 0;
      console.log(`Error screen detected: ${isErrorScreen}`);
      
      if (isErrorScreen) {
        const errorText = await errorBoundary.first().textContent();
        console.log(`Error text: ${errorText}`);
      }
    }

    // Wait additional time to catch any delayed errors
    console.log('\n=== WAITING 30 MORE SECONDS ===');
    await page.waitForTimeout(30000);

    console.log('\n=== FINAL ERROR CHECK ===');
    console.log('Total console errors:', errors.length);
    errors.forEach(e => console.log('ERROR:', e));
    
    console.log('\nTotal console warnings:', warnings.length);
    warnings.slice(0, 20).forEach(w => console.log('WARNING:', w));
    
    console.log('\nTotal network errors:', networkErrors.length);
    networkErrors.forEach(e => console.log('NETWORK ERROR:', e));

    // Final check for purple screen
    const finalErrorBoundary = page.locator('#root > div:has-text("Error"), [role="alert"]:has-text("Error"), .error-boundary');
    const isFinalErrorScreen = await finalErrorBoundary.count() > 0;
    console.log('\n=== FINAL PURPLE SCREEN CHECK ===', isFinalErrorScreen);

    // Take final screenshot
    await page.screenshot({ path: 'final-screenshot.png', fullPage: true });
    console.log('Final screenshot saved');
  });
});
