# Contributing to Findix365

Thank you for contributing to Findix365. This project is a free and open-source local-first CRM and ERP platform built to help small businesses organize their work, manage customers, and grow.

## Development Workflow

1. Fork the repository and create a branch from `main` using a descriptive name (`feat/...`, `fix/...`, `refactor/...`, `docs/...`).
2. Keep `.env`, `profiles.json`, `api_config.json`, `ai_assistant_config.json`, `logs/`, and `cache/` untracked. Never commit real credentials, customer data, or API keys.
3. Keep all public code, documentation, and commit messages clean and emoji-free, with full bilingual Turkish (TR) and English (EN) UI translation coverage.
4. Use Conventional Commits (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`).
5. Verify your changes before opening a Pull Request:

```powershell
python -m compileall -q main.py src tests
python -m unittest discover -s tests -v
```
