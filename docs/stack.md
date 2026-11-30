# Tech Stack & Engineering Standards (`stack.md`)

## 1. Approved Stack
- **Frontend:** [e.g., React 19, TypeScript, Tailwind CSS]
- **Backend:** [e.g., Python 3.12, FastAPI, Pydantic v2]
- **Database & Cache:** [e.g., PostgreSQL 16, Redis 7]
- **Infrastructure:** [e.g., Docker Compose, S3-compatible storage]

## 2. Approved Libraries (Do not add others without approval)
- `[package-name]`: [Specific role]

## 3. Directory Structure
```text
src/
├── api/          # Route handlers & request validation
├── core/         # Config, DB connections, auth dependencies
├── models/       # ORM / database models
├── schemas/      # DTOs / Pydantic / Zod schemas
├── services/     # Core business logic
└── tests/        # Unit & integration tests
```

## 4. Coding Conventions
- [e.g., All I/O operations must be async; validate all external inputs at API boundary]
- [e.g., Use structured JSON error responses]

## 5. Environment Variables & Commands
- **Required `.env` keys:** `DATABASE_URL`, `REDIS_URL`, `SECRET_KEY`
- **Dev Server:** `[command]`
- **Run Tests:** `[command]`
- **Lint / Typecheck:** `[command]`