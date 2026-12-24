import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:4187";
export default defineConfig({
  testDir: "./tests/e2e",
  use: { baseURL, viewport: { width: 1600, height: 1000 }, trace: "retain-on-failure" },
  webServer: {
    command: "VITE_DATA_MODE=demo npm run build -- --outDir dist-demo && npm run preview -- --outDir dist-demo --host 127.0.0.1 --port 4187 --strictPort",
    url: baseURL
  }
});
