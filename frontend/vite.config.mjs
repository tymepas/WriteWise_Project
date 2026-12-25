import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  // All API calls are same-origin. Neither dotenv nor public env substitution is needed.
  envDir: false,
  envPrefix: [],
  server: {
    host: "127.0.0.1",
    port: 3000,
    strictPort: true,
    cors: false,
    proxy: { "^/api(?:/|$)": "http://127.0.0.1:8001" },
    fs: {
      // Keep the default sensitive-file exclusions and keep replay fixtures private.
      deny: [".env", ".env.*", "*.{crt,pem,key,p12,pfx,cer,der}", ".npmrc", ".yarnrc.yml", "**/.git/**", "**/e2e/**", "**/e2e-integrated/**"],
    },
  },
  build: {
    outDir: "build",
    target: ["chrome111", "edge111", "firefox114", "safari16.4", "ios16.4"],
    sourcemap: false,
  },
});
