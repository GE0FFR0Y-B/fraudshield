import { defineConfig } from '@playwright/test';

// Prérequis : backend démarré avec SEED_DEMO_DATA=true et frontend construit (servi sur :8000),
// ou `npm run dev` (port 5173). Variable E2E_BASE_URL pour changer l'adresse.
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  use: { launchOptions: process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {}, baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:8000', trace: 'retain-on-failure' },
});
