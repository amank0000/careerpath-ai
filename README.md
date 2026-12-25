# CareerPath AI — SIH25094

A responsive, installable-PWA-ready student guidance MVP connecting student profiles, an explainable interest assessment, career/course pathways, roadmaps, official college and scholarship portals, learning resources, saved items, and a grounded AI counsellor.

## What is implemented

- Student registration, login, logout and account-specific profile data.
- HttpOnly cookie-based JWT session; Argon2 password hashing.
- Student profile: academic level, location, subjects, interests, skills, budget preference and career goal.
- Five-question interactive assessment with transparent scoring and stored results.
- Explainable hybrid pathway ranking using assessment scores and profile signals.
- Dynamic career roadmap for each pathway.
- College discovery through official AISHE and UGC links (no fabricated college listings, fees, cutoffs or live seat claims).
- Scholarship, employment, youth-opportunity and exam portal links (official portals; scheme/vacancy status must be verified live).
- Learning resources from SWAYAM and Skill India Digital Hub.
- RAG-style local retrieval chatbot grounded in pathway content and official portal descriptions; optional OpenAI-compatible LLM integration.
- Student dashboard, saved resources/pathways and basic admin overview/content-link endpoint.
- Responsive UI with mobile navigation, assessment progress, charts-ready architecture, PWA manifest and accessible form labels.

## Architecture

- Frontend: React 18 + Vite + TypeScript-ready JavaScript, Lucide icons, Recharts, custom responsive CSS.
- Backend: FastAPI, SQLAlchemy, SQLite by default.
- Production database: PostgreSQL via `DATABASE_URL`.
- Authentication: JWT stored in an HttpOnly, SameSite=Lax cookie; Argon2 password hashes.
- AI: deterministic explainable scoring + retrieval over a curated knowledge corpus; optional OpenAI-compatible Chat Completions endpoint.

## Run locally

Requirements: Python 3.10+ and Node.js 18+.

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit SECRET_KEY before using outside local development.
uvicorn main:app --reload --port 8000
```

API health: http://localhost:8000/api/health  
Interactive API docs: http://localhost:8000/docs

### 2. Frontend

In a second terminal:

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open http://localhost:5173.

### 3. Create an administrator (explicit server-side promotion)

Register your intended admin account normally in the UI. Then, from the backend directory, run `python promote_admin.py admin-email@example.com`. This is a deliberate server-side action; users cannot grant themselves admin privileges by choosing a particular email address. Keep shell/database access restricted.

## Optional LLM integration

The counsellor works without an LLM key using local retrieval and conservative fallback answers. To enable generated responses, set these in `backend/.env`:

```env
OPENAI_API_KEY=your_key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
```

Retrieved context is passed to the model with instructions not to invent current admissions, cutoffs, fees, scholarship eligibility, dates or vacancies. The UI still advises users to verify time-sensitive facts on official portals. Use a provider/model only after reviewing its privacy, retention and data-processing terms. Avoid sending sensitive personal details to third-party AI services.

## Official source links included

- AISHE: https://aishe.gov.in/
- UGC: https://www.ugc.gov.in/
- National Scholarship Portal: https://scholarships.gov.in/
- National Career Service: https://www.ncs.gov.in/
- MY Bharat: https://mybharat.gov.in/
- SWAYAM: https://swayam.gov.in/
- Skill India Digital Hub: https://www.skillindiadigital.gov.in/
- National Testing Agency: https://nta.ac.in/

These links are starting points, not a claim that a particular scheme, vacancy, course or admission window is currently open. Always verify current details on the official portal and the institution's own website.

## Deployment notes

### Backend (Render or similar)
- Set the root directory to `backend`.
- Build command: `pip install -r requirements.txt`.
- Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`.
- Set `SECRET_KEY` to a long random secret, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=none` (when frontend and backend are on different sites), and `CORS_ORIGINS` to the deployed frontend origin.
- Prefer a shared custom domain or same-site deployment for frontend and backend. If using separate sites such as Vercel + Render, use `COOKIE_SECURE=true` and `COOKIE_SAMESITE=none`; browsers may still restrict third-party cookies. Configure a persistent PostgreSQL database and set `DATABASE_URL` to its connection string. Add `psycopg[binary]` to requirements if using a `postgresql+psycopg://` URL.

### Frontend (Vercel or similar)
- Set root directory to `frontend`.
- Build command: `npm run build`.
- Output directory: `dist`.
- Set `VITE_API_URL` to the backend origin. The frontend uses credentialed requests; configure backend CORS with the exact frontend origin and HTTPS.

## MVP limitations / next production steps

1. Replace the SQLite local database with managed PostgreSQL and add Alembic migrations, backups and monitoring.
2. Move admin-managed resources from the in-memory list into database tables with audit logs and source-review status.
3. Add email verification, password reset, rate limiting, CSRF/origin protections, account deletion/export and consent controls.
4. Add verified college/course/scholarship datasets through approved official APIs or curated imports, including source URL, last-verified date and data owner. Do not scrape restricted portals.
5. Expand assessment with validated question banks and expert review; current quiz is an interest exploration tool, not a psychometric test.
6. Add multilingual UI translations and tested Indic-language speech-to-text/text-to-speech. The current counsellor has a basic Hindi fallback; language quality needs review by fluent speakers.
7. Add recommendation evaluation, fairness checks, explanation logs and human-counsellor escalation.
8. Add tests, CI, security scanning, observability, privacy policy and accessibility audit before public launch.

## Data and privacy

Student profile and assessment records are stored in the configured database and scoped by authenticated user ID. Passwords are never stored in plaintext. The optional LLM integration may transmit the user's chat message and retrieved context to the configured provider; disable it for deployments that require fully local processing. This repository is a hackathon MVP and has not undergone an independent security audit.
