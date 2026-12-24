# WriteWise frontend

The frontend uses React 18, Vite 8 and Tailwind 3. Prefer Node 24 LTS within `^22.18.0 || ^24.0.0`. Only 24.20.0 was tested locally. From this directory run `npm ci` and `npm start` to serve http://127.0.0.1:3000. Only run workflows against a known backend on port 8001. No frontend dotenv file is required.

For synthetic responses without any backend, run `npm run build`, then `npm run preview:mock` and open http://127.0.0.1:4180.

- `npm run dev` is equivalent to `npm start`.
- `npm run build` requires zero ESLint warnings, bundles the application, emits `build/` and checks inline scripts against the deployment policy.
- `node --test scripts/lint.test.cjs` checks the build gate and three component examples.
- `npm test` watches in an interactive terminal. `npm run test:unit` runs once.
- `npm run test:e2e` rebuilds and runs mocked Playwright tests.
- `npm run test:integrated` uses the existing build and starts a scripted FastAPI server with fake providers.

See [migration and safe setup](../docs/VITE_MIGRATION.md) and [frontend testing](../docs/FRONTEND_TESTING.md).
