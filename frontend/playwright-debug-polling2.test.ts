import { test, expect } from '@playwright/test';

test('Debug polling intervals - full', async ({ page }) => {
  const requests: { url: string; timestamp: number; status?: number }[] = [];
  page.on('request', request => {
    if (request.url().includes('/paper/market/') || request.url().includes('/api/v1/market/')) {
      requests.push({ url: request.url(), timestamp: Date.now() });
    }
  });
  
  page.on('response', response => {
    const req = requests.find(r => r.url === response.url() && !r.status);
    if (req) {
      req.status = response.status();
    }
  });

  await page.goto('http://localhost:5173/markets');
  await page.waitForLoadState('networkidle');
  await page.waitForSelector('[data-testid="selected-symbol"]', { timeout: 10000 });

  console.log('Initial requests:', requests.length);
  
  await page.waitForTimeout(65000);

  const quoteRequests = requests.filter(r => r.url.includes('/paper/market/quote/'));
  const batchRequests = requests.filter(r => r.url.includes('/api/v1/market/quotes/batch'));
  const otherRequests = requests.filter(r => !r.url.includes('/paper/market/quote/') && !r.url.includes('/api/v1/market/quotes/batch'));

  console.log('\n=== QUOTE REQUESTS ===');
  quoteRequests.forEach(r => console.log(`${r.url} at ${r.timestamp} status: ${r.status}`));
  
  console.log('\n=== BATCH REQUESTS ===');
  batchRequests.forEach(r => console.log(`${r.url} at ${r.timestamp} status: ${r.status}`));

  console.log('\n=== OTHER REQUESTS ===');
  otherRequests.forEach(r => console.log(`${r.url} at ${r.timestamp} status: ${r.status}`));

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
