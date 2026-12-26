import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests/sandbox",
  timeout: 70000,
  expect: { timeout: 3200 },
  use: { baseURL: "http://127.0.0.1:4198", actionTimeout: 4500 },
  projects: [
    { name: "desktop", use: { viewport: { width: 1440, height: 980 } } },
    {
      name: "mobile",
      use: {
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
  webServer: {
    command:
      "npm run build:sandbox && python3 -m http.server 4198 --bind 127.0.0.1 --directory dist-sandbox",
    url: "http://127.0.0.1:4198",
    stderr: "ignore",
  },
});
