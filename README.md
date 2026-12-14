# Hackathon Radar

An agent that collects, de-duplicates, verifies and ranks upcoming hackathons and
tech events a VIT Vellore student can actually join — with honest, quote-verified
eligibility labels and working, re-checked registration links.

Built for TinyFish × GDG Build Day (Bounty 3).

## Repository layout

```
hackathon_radar/
├── PLAN.md        # the build spec
├── core/          # backend — FastAPI + the TinyFish/Gemini pipeline (see core/README.md)
└── frontend/      # UI — Next.js dashboard (see frontend/README.md)
```

The UI talks to the backend over the HTTP API defined in `core/README.md` (and
PLAN.md §9). No shared code — they integrate purely over that contract.

## Run it locally (two terminals)

**1 — Backend (http://localhost:8000):**

```bash
cd core
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # add TINYFISH_API_KEY (and GEMINI_API_KEY for eligibility/Luma)
uvicorn radar.api:app --reload
```

API docs: http://localhost:8000/docs

**2 — Frontend (http://localhost:3000):**

```bash
cd frontend
yarn install      # or: npm install
yarn dev          # or: npm run dev
```

The UI reads the backend URL from `NEXT_PUBLIC_RADAR_API_URL` (default
`http://localhost:8000`); the backend's default `CORS_ORIGINS` already allows
`:3000` and `:5173`, so no extra config is needed for local dev.

### Email sign-in (optional)

The dashboard is behind an email-code sign-in. To enable it, set `RESEND_API_KEY`
and `RADAR_AUTH_FROM` (a Resend-verified sender) in the frontend environment.
Without them the app runs but the login step reports that email sign-in is not
configured.

## More

- Backend details, full API, cost/trust notes and limitations: **`core/README.md`**
- Frontend details: **`frontend/README.md`**
