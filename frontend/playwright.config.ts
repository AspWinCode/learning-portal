import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts',
  use: {
    baseURL: 'http://127.0.0.1:14173',
    launchOptions: { executablePath: process.env.E2E_CHROMIUM_PATH },
  },
  webServer: [
    {
      command: 'python e2e_login.py',
      cwd: '../backend',
      url: 'http://127.0.0.1:18081/api/v1/health',
      timeout: 90000,
    },
    {
      command: 'npm run preview -- --host 127.0.0.1 --port 14173 --strictPort',
      env: { VITE_DEV_API_PROXY: 'http://127.0.0.1:18081' },
      url: 'http://127.0.0.1:14173/login',
    },
  ],
});
