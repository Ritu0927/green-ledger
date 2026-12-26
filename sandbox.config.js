import { defineConfig } from "vite";
import { readFileSync } from "node:fs";
export default defineConfig({
  root: "src/sandbox",
  base: "./",
  publicDir: false,
  plugins: [
    {
      name: "preserve-tour",
      generateBundle() {
        const notices = [
          "react/LICENSE",
          "react-dom/LICENSE",
          "scheduler/LICENSE",
          "react-router/LICENSE.md",
          "react-router-dom/LICENSE.md",
        ]
          .map(
            (path) =>
              path.split("/")[0] +
              "\n" +
              readFileSync("node_modules/" + path, "utf8"),
          )
          .join("\n\n");
        this.emitFile({
          type: "asset",
          fileName: "third-party-notices.txt",
          source: notices,
        });

        for (const [fileName, source] of [
          ["tour.html", "index.html"],
          ["evaluation.html", "evaluation.html"],
        ]) {
          const html = readFileSync("site/" + source, "utf8")
            .replace(
              'href="./index.html">Back to walkthrough',
              'href="./tour.html">Back to walkthrough',
            )
            .replace(
              "<header><div>",
              '<header><div><a href="./index.html">Sandbox</a>',
            );
          this.emitFile({ type: "asset", fileName, source: html });
        }
      },
    },
  ],
  build: {
    modulePreload: false,
    outDir: "../../dist-sandbox",
    emptyOutDir: true,
    assetsInlineLimit: 0,
  },
});
