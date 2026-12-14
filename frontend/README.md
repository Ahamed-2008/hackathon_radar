# Hackathon Radar frontend

The dashboard uses Next.js, React, TypeScript, Tailwind CSS, and shadcn/ui. The layout, sidebar pattern, styles, and UI primitives come from the [Chetan-KK dashboard template](https://github.com/Chetan-KK/dashboard-template/tree/9419690e1197c92e71cee62b8696e846a8e1e588). See [LICENSE](LICENSE).

From this directory, install with `yarn install --frozen-lockfile` and run `yarn dev`. Open http://localhost:3000.

Start the FastAPI pipeline separately at http://localhost:8000. The API URL can be overridden with `NEXT_PUBLIC_RADAR_API_URL` in `.env.local`. Include the frontend origin in the backend's `CORS_ORIGINS`.

The dashboard sends a student profile, listens to the run's SSE stream, then loads the ranked results. Verification, re-ranking, and downloads depend on their respective backend milestones. A 501 response is shown as an unavailable feature.

## Email verification

Next.js handles dashboard sign-in. Create `.env.local` in this directory with:

```dotenv
RESEND_API_KEY=
RADAR_AUTH_FROM="Hackathon Radar <login@your-verified-domain.example>"
RADAR_AUTH_ORIGIN=http://localhost:3000
```

Use a Resend API key and an address on a verified sender domain. Set `RADAR_AUTH_ORIGIN` to the exact public HTTPS origin when deploying. Run one long-lived Next.js server for the demo. Verification codes and sessions use in-memory storage, so a restart clears them and multiple instances require a shared store.

The login protects the Next.js dashboard page. FastAPI endpoints keep their existing access rules.
