# student-guide frontend

Next.js 15 (App Router) + Tailwind 3, Arabic (RTL) and French.

- Configure the backend URL: copy `.env.local.example` to `.env.local` (`NEXT_PUBLIC_API_URL`, default `http://localhost:8000`).
- `npm run dev` serves on http://localhost:3001 (the backend CORS origin).
- `npx playwright test` runs the e2e tests (backend calls are mocked; no API needed).
