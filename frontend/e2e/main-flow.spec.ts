import { expect, test } from '@playwright/test';

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('fs_lang', 'fr'));
});

const PASSWORD = process.env.DEMO_PASSWORD ?? 'FraudShield#2026';

async function login(page, user: string) {
  await page.goto('/login');
  await page.getByLabel(/E-mail ou nom|Email or username/).fill(`${user}@fraudshield.local`);
  await page.getByLabel(/Mot de passe|Password/).fill(PASSWORD);
  await page.getByRole('button', { name: /Se connecter|Sign in/ }).click();
}

test('connexion, bascule FR/EN, tableau de bord et traitement d\'une alerte', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('button', { name: 'EN', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  await page.getByRole('button', { name: 'FR', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Connexion' })).toBeVisible();

  await login(page, 'analyste');
  await expect(page.getByRole('heading', { name: 'Tableau de bord' })).toBeVisible();
  await page.getByRole('button', { name: 'EN', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();

  await page.getByRole('link', { name: 'Alert centre' }).click();
  await page.locator('tbody tr').first().click();
  await expect(page.getByText('Why this alert?')).toBeVisible();
  await expect(page.getByText(/not proof of fraud/i).first()).toBeVisible();

  // un analyste ne voit pas l'administration
  await expect(page.getByRole('link', { name: 'Administration' })).toHaveCount(0);
});

test('mauvais mot de passe : message clair', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel(/E-mail ou nom/).fill('analyste@fraudshield.local');
  await page.getByLabel(/Mot de passe/).fill('incorrect');
  await page.getByRole('button', { name: 'Se connecter' }).click();
  await expect(page.getByRole('alert')).toContainText('Identifiants incorrects');
});
