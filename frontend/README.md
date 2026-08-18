# Frontend — ResumeMatch AI

Next.js (App Router) + TypeScript + Tailwind CSS v4.
See the [project README](../README.md) for the full picture.

```bash
npm install
cp .env.example .env.local     # point NEXT_PUBLIC_API_URL at your backend
npm run dev                    # http://localhost:3000
```

Checks:

```bash
npx eslint .          # lint
npx tsc --noEmit      # type check
npm run build         # production build
```
