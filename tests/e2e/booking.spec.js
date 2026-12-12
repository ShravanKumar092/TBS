import { test, expect } from '@playwright/test'
import { mkdirSync } from 'node:fs'

const adminEmail = 'e2e-admin@example.com'
const adminPassword = 'e2e-password-at-least-twelve'

async function createEvent(request) {
  const login = await request.post('http://127.0.0.1:8765/api/auth/login', { data: { email: adminEmail, password: adminPassword } })
  const { access_token: token } = await login.json()
  const starts = new Date(Date.now() + 3 * 86400000).toISOString()
  const event = await request.post('http://127.0.0.1:8765/api/events', {
    headers: { Authorization: `Bearer ${token}` },
    data: { code: `E2E-${Date.now()}`, name: 'E2E Night Market', venue: 'Test Hall', category: 'concert', starts_at: starts, price: 35, seats_available: 12, description: 'Playwright journey' },
  })
  expect(event.ok()).toBeTruthy()
  return event.json()
}

test('member searches, books, views ticket QR, and cancels', async ({ page, request }) => {
  mkdirSync('screenshots', { recursive: true })
  await createEvent(request)
  await page.goto('/')
  await page.getByRole('button', { name: 'Find your next event' }).click()
  await page.getByPlaceholder('Alex Morgan').fill('Taylor Member')
  const email = `member-${Date.now()}@example.com`
  await page.getByPlaceholder('you@example.com').fill(email)
  await page.getByPlaceholder('At least 8 characters').fill('test-password-123')
  await page.getByRole('button', { name: 'Create my account' }).click()
  await expect(page.getByRole('heading', { name: 'E2E Night Market' })).toBeVisible()
  await page.getByPlaceholder('Artists, venues, the feeling…').fill('E2E Night')
  await expect(page.getByRole('heading', { name: 'E2E Night Market' })).toBeVisible()
  await page.getByRole('button', { name: 'Book' }).click()
  await page.getByRole('button', { name: 'Confirm booking' }).click()
  await expect(page.getByText(/ticket(?:s)? secured for E2E Night Market/)).toBeVisible()
  await page.getByRole('button', { name: 'My tickets' }).click()
  await expect(page.getByRole('heading', { name: 'E2E Night Market' })).toBeVisible()
  await page.getByRole('button', { name: 'View passes' }).click()
  await expect(page.locator('.ticket-pass-list img')).toHaveCount(1)
  await page.screenshot({ path: 'screenshots/member-booking.png', fullPage: true })
  await page.getByRole('button', { name: 'Cancel booking' }).click()
  await expect(page.getByText(/Booking cancelled/)).toBeVisible()
  await expect(page.locator('.status-cancelled')).toBeVisible()
  await expect(page.locator('.ticket-pass-list')).toHaveCount(0)
})

test('admin can create an event', async ({ page }) => {
  mkdirSync('screenshots', { recursive: true })
  await page.goto('/')
  await page.getByRole('button', { name: 'Log in', exact: true }).click()
  await page.getByPlaceholder('you@example.com').fill(adminEmail)
  await page.getByPlaceholder('Your password').fill(adminPassword)
  await page.getByRole('button', { name: 'Log in to Encore' }).click()
  await expect(page.getByRole('button', { name: /Add event/ })).toBeVisible()
  await page.getByRole('button', { name: /Add event/ }).click()
  await page.getByPlaceholder('EVT-042').fill(`ADMIN-${Date.now()}`)
  await page.getByLabel('Event name').fill('Admin E2E Event')
  await page.getByLabel('Venue').fill('Admin Test Venue')
  await page.getByLabel('Date & time').fill(new Date(Date.now() + 5 * 86400000).toISOString().slice(0, 16))
  await page.getByLabel('Price').fill('22')
  await page.getByLabel('Seats available').fill('40')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByRole('heading', { name: 'Admin E2E Event' })).toBeVisible()
  await page.screenshot({ path: 'screenshots/admin-events.png', fullPage: true })
})
