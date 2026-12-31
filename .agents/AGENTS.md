# Findix365 - Project Rules

## Git Version Control (Branch + PR)
Follow this workflow for every feature and bug fix:

1. Create a descriptive branch from `main` (`feat/...`, `fix/...`, `refactor/...`, `docs/...`).
2. Verify changes with `python -m compileall -q main.py src tests` and `python -m unittest discover -s tests -v`.
3. Write clean, atomic Conventional Commits in English without emojis, AI attribution signatures, or invisible Unicode characters.
4. Never commit `.env`, `profiles.json`, `api_config.json`, logs, or SQLite databases.
5. Push your branch to `origin` and open a Pull Request against `main`.

Remote: https://github.com/EmirhanYAZICI/Findix365.git

## Commit Message Format
- `feat`: new feature
- `fix`: bug fix
- `refactor`: code restructuring without changing external behavior
- `test`: unit and regression tests
- `docs`: documentation updates
- `chore`: tooling, dependencies, and configuration
