# Contributing to Rung

Thanks for wanting to help. Rung is a Codeforces progress tracker — it turns your submissions into a daily plan: which topic is weak, which problem to solve today, and what to revise. Every contribution, from a typo fix to a feature, is welcome.

## Getting started

You need Python 3.12+ and Node.js 20+.

Backend (FastAPI, port 8004):

```bash
cd backend
py -m venv .venv && .venv\Scripts\activate   # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt -r requirements-test.txt
cp .env.example .env                          # fill in SECRET_KEY (any long random string for local dev)
uvicorn app.main:app --host 127.0.0.1 --port 8004
```

Frontend (React + Vite, port 5173):

```bash
cd frontend
npm install
npm run dev                                   # http://localhost:5173
```

The Vite dev server proxies `/api` to the backend on port 8004, so no extra configuration is needed locally. Database migrations run automatically at backend startup; locally the backend uses SQLite unless `DATABASE_URL` points elsewhere. The ML model trains in a background thread on first boot if no artifact exists yet — that is expected.

## Running tests

Backend (pytest, from the `backend/` directory):

```bash
cd backend
python -m pytest
```

Frontend (Node's built-in test runner, from the `frontend/` directory):

```bash
cd frontend
npm test
npm run build    # TypeScript typecheck (tsc -b) + production build
```

Please run the tests for the side you touched before opening a PR — and the frontend build if you changed any TypeScript.

## Picking an issue

Look for issues labelled [`good first issue`](https://github.com/Khalid635/rung/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) — they are small, well-scoped tasks with acceptance criteria spelled out, and a good way to learn the codebase. To pick one up, comment on the issue ("I'd like to work on this") so it can be assigned to you, then open a pull request that links it (`Fixes #123`). If you get stuck, ask in the issue; there are no silly questions, and a maintainer replies within 48 hours.

## Pull requests

1. Fork the repo, create a branch from `main` (`feat/...`, `fix/...` or `docs/...`).
2. Keep the PR focused — one feature or fix per PR.
3. Describe what changed, how you tested it, and what you could **not** verify.
4. A maintainer will review within 48 hours; be ready for a round or two of review comments.

## Code style

Backend (`backend/app/`):

- FastAPI + SQLAlchemy + Alembic. Schema changes need an Alembic migration in `backend/alembic/versions/` — never edit a shipped migration.
- Dependencies are pinned in `backend/requirements.txt`; do not bump versions casually. Test-only dependencies go in `backend/requirements-test.txt`.
- Security patterns are deliberate: passwords are Argon2-hashed, sensitive endpoints are rate-limited, and secrets come from the environment only. Never commit a real `.env`, token or key. Match the existing patterns when adding endpoints (see `app/ratelimit.py` and `app/auth.py`).
- New backend behavior should come with a pytest test in `backend/tests/`.

Frontend (`frontend/src/`):

- TypeScript strict; `npm run build` runs `tsc -b` and must pass with 0 errors.
- Tailwind CSS 4, dark theme with a single teal accent. Reuse the components in `src/components/` before adding new ones.
- The UI is bilingual (English + Bangla). Every new user-facing string needs a key in `src/i18n/dict.ts` and a translation in **both** `src/i18n/en.ts` and `src/i18n/bn.ts` — the two files must keep identical key sets.
- Pure logic in `src/lib/` should have a `*.test.ts` next to it (run with `npm test`); if you add a test file, add it to the `test` script in `frontend/package.json`.

## Reporting bugs and security issues

For bugs, open an issue with: what happened, what you expected, steps to reproduce, and your browser/OS. Never paste tokens, passwords or cookies into an issue. For security vulnerabilities, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.
