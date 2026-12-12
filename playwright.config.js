import { defineConfig, devices } from '@playwright/test'

const apiCommand = 'python -m alembic upgrade head && python -m app.e2e_bootstrap && python -m uvicorn app.main:app --host 127.0.0.1 --port 8765'

export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { outputFolder: 'playwright-report', open: 'never' }]],
  use: { baseURL: 'http://127.0.0.1:15173', trace: 'retain-on-failure', screenshot: 'only-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], ...(process.platform === 'win32' ? { channel: 'chrome' } : {}) } }],
  webServer: [
    { command: apiCommand, url: 'http://127.0.0.1:8765/health/ready', reuseExistingServer: false, timeout: 120_000, env: { DATABASE_URL: 'sqlite:///./e2e.db', API_PROXY_TARGET: 'http://127.0.0.1:8765', ENVIRONMENT: 'test', JWT_SECRET: 'e2e-only-secret-that-is-more-than-thirty-two-characters', EMAIL_DELIVERY: 'console', PAYMENTS_MODE: 'demo' } },
    { command: 'npm run dev -- --host 127.0.0.1 --port 15173', url: 'http://127.0.0.1:15173', reuseExistingServer: false, timeout: 60_000, env: { API_PROXY_TARGET: 'http://127.0.0.1:8765' } },
  ],
})
