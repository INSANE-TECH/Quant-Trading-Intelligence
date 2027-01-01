import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  testMatch: ['playwright-*.test.ts'],
  use: {
    headless: true,
    viewport: { width: 1280, height: 720 },
  },
  timeout: 120000,
});