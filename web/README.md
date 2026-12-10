# Web

The website for Grumble, an open-source data platform for the CFPB consumer complaint database. It is a
TanStack Start app on Cloudflare Workers that reads small JSON files the pipeline publishes into
`public/data/`. It needs no secrets.

```bash
bun install
bun run dev        # http://localhost:3000
bun run check      # lint, types, unit tests and a dry-run build
bun run test:e2e   # browser tests, including accessibility checks in light and dark mode
```

Without published data the pages have no numbers to show. To see real numbers, run the pipeline from the
repository root first (see the main README), which writes `public/data/site.json`. The browser tests
fall back to small fixtures in `e2e/fixtures/`.

## Layout

- `src/routes/`: the pages. `index.tsx` is the home page and `status.tsx` the status page.
- `src/components/grumble/`: the sections of the home page (charts, the pipeline panel, the API check).
- `src/components/site/`: shared layout pieces (section, heading, backdrop).
- `src/lib/`: the data contracts (zod schemas for `site.json` and `status.json`) and their tests.
- `e2e/`: Playwright browser tests.

## Deploy

`bun run deploy` builds the site and deploys it with Cloudflare's `cf` CLI (sign in once with
`cf auth login`). The site's data is deployed from the scheduled run's checkout, only after every data
test passes; see [operations](../docs/operations.md).
