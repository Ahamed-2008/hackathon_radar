# Hackathon Radar frontend

The dashboard uses Next.js, React, TypeScript, Tailwind CSS, and shadcn/ui. The layout, sidebar pattern, styles, and UI primitives come from the [Chetan-KK dashboard template](https://github.com/Chetan-KK/dashboard-template/tree/9419690e1197c92e71cee62b8696e846a8e1e588). See [LICENSE](LICENSE).

From this directory, install with `yarn install --frozen-lockfile` and run `yarn dev`. Open http://localhost:3000.

Start the FastAPI pipeline separately at http://localhost:8000. The API URL can be overridden with `NEXT_PUBLIC_RADAR_API_URL` in `.env.local`. Include the frontend origin in the backend's `CORS_ORIGINS`.

The dashboard sends a student profile, listens to the run's SSE stream, then loads the ranked results. Verification, re-ranking, and downloads depend on their respective backend milestones. A 501 response is shown as an unavailable feature.
