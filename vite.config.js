import { defineConfig } from "vite";

export default defineConfig({
  server: {
    host: "127.0.0.1",
    port: 5179,
    strictPort: true,
    fs: {
      deny: [
        "**/.env*",
        "**/backend/**",
        "**/.git/**",
        "**/*.{pem,crt}",
        "**/data/{synthetic,independent-v1,native-v1,ocr-v1,reconciliation,reference}/**",
        "**/.{ocr,venv}/**",
      ],
    },
  },
});
