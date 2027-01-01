import { test, expect } from '@playwright/test';

test('Debug polling intervals', async ({ page }) => {
  const requests: { url: string; timestamp: number }[] = [];
  page.on('request', request => {
    if (request.url().includes('/paper/market/')) {
      requests.push({ url: request.url(), timestamp: Date.now() });
    }
  });

  await page.goto('http://localhost:5173/markets');
  await page.waitForLoadState('networkidle');
  await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

  console.log('Initial requests:', requests.length);
  
  await page.waitForTimeout(65000);

  const quoteRequests = requests.filter(r => r.url.includes('/paper/market/quote/'));
  const batchRequests = requests.filter(r => r.url.includes('/api/v1/market/quotes/batch'));

  console.log('=== ALL REQUESTS ===');
  requests.forEach(r => console.log(`${r.url} at ${r.timestamp}`));
  
  console.log('\n=== QUOTE REQUESTS ===');
  quoteRequests.forEach(r => console.log(`${r.url} at ${r.timestamp}`));
  
  console.log('\n=== BATCH REQUESTS ===');
  batchRequests.forEach(r => console.log(`${r.url} at ${r.timestamp}`));

  if (quoteRequests.length >= 2) {
    const intervals = [];
    for (let i = 1; i < quoteRequests.length; i++) {
      intervals.push(quoteRequests[i].timestamp - quoteRequests[i-1].timestamp);
    }
    console.log('\nQuote intervals (ms):', intervals);
    const avg = intervals.reduce((a,b) => a+b, 0) / intervals.length;
    console.log('Avg interval:', avg, 'ms');
  }
});
