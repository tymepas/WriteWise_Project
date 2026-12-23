// craco.config.js
const path = require("path");
require("dotenv").config();

let webpackConfig = {
  eslint: {
    configure: {
      extends: ["plugin:react-hooks/recommended"],
      rules: {
        "react-hooks/rules-of-hooks": "error",
        "react-hooks/exhaustive-deps": "warn",
      },
    },
  },
  webpack: {
    alias: {
      '@': path.resolve(__dirname, 'src'),
    },
    configure: (webpackConfig) => {

      // Add ignored patterns to reduce watched directories
        webpackConfig.watchOptions = {
          ...webpackConfig.watchOptions,
          ignored: [
            '**/node_modules/**',
            '**/.git/**',
            '**/build/**',
            '**/dist/**',
            '**/coverage/**',
            '**/public/**',
        ],
      };
      return webpackConfig;
    },
  },
  // Unit and component tests (craco test = CRA's Jest). Browser tests use Playwright (e2e/).
  jest: {
    configure: {
      moduleNameMapper: {
        "^@/(.*)$": "<rootDir>/src/$1",
        // Jest 27 cannot load axios' ES module entry; use its CommonJS build.
        "^axios$": "axios/dist/node/axios.cjs",
        // Jest 27 does not read package "exports" subpaths; this is the CommonJS development entry.
        "^@radix-ui/primitive/is-development$": "@radix-ui/primitive/dist/internal/is-development.true.js",
      },
    },
  },
};

module.exports = webpackConfig;
