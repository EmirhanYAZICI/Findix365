# Contributing to Findix24

Thank you for contributing to Findix24. This project is an open-source local-first ERP and CRM workstation built for small businesses.

## Development Workflow

1. Fork the repository and create a branch from `main` using a descriptive name (`feat/...`, `fix/...`, `refactor/...`, `docs/...`).
2. Keep `.env`, `profiles.json`, `api_config.json`, `logs/`, and `cache/` untracked. Never commit real credentials, customer data, or API keys.
3. Keep all code, documentation, UI labels, and commit messages in clear English without emojis.
4. Use Conventional Commits (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`).
5. Verify your changes before opening a Pull Request:

```powershell
python -m compileall -q main.py src tests
python -m unittest discover -s tests -v
```
