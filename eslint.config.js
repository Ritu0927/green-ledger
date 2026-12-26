import js from "@eslint/js";
import globals from "globals";

export default [
  { ignores: ["dist/**", "dist-demo/**", "dist-sandbox/**", "coverage/**", "playwright-report/**", "test-results/**", "**/.*/**"] },
  js.configs.recommended,
  {
    files: ["**/*.{js,jsx}"],
    languageOptions: {
      globals: globals.browser,
      parserOptions: { ecmaFeatures: { jsx: true } }
    },
    rules: {
      "no-unused-vars": ["error", { varsIgnorePattern: "^React$", argsIgnorePattern: "^_" }]
    }
  }
];
