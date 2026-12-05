# Contributing to Letterhead Studio

Thank you for contributing to **Letterhead Studio**!

## Development Setup

### Backend
```bash
cd backend
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
pnpm install
pnpm run dev
```

## Quality Checks Before Opening a Pull Request

1. Backend tests:
   ```bash
   cd backend && pytest -v
   ```
2. Frontend typecheck, lint & build:
   ```bash
   cd frontend && pnpm exec tsc --noEmit && pnpm run lint && pnpm run build
   ```
3. Never commit personal/customer PDFs, `.env` files, or secrets. Keep test fixtures purely synthetic.

## License
All contributions are licensed under the project's GNU AGPL-3.0 license (see [LICENSE](LICENSE)).
