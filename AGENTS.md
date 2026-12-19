# Repository Guidelines

## Project Structure

The Python package lives in `antispam/`. Start with `__main__.py` for polling and `bot.py` for membership and moderation rules. Keep evidence extraction in `evidence.py`, SQLite progress in `store.py`, HTTP transport in `api.py`, and provider-specific request and response formats in `providers.py`.

`config.py` loads environment settings. `evaluate.py` scores labeled inputs from `examples/reviews.jsonl` and `examples/profiles.jsonl` and generates offline reports from saved predictions such as `docs/examples/predictions.jsonl`. Automated tests live in `tests/`.

## Build, Test, and Development

Run commands from the repository root with Python 3.11+ and SQLite. The bot has no third-party runtime dependencies. Install Ruff separately for development.

- `python3 -m unittest -v` runs the full suite.
- `python3 -m unittest tests.test_bot -v` runs moderation tests.
- `ruff check .` and `ruff format --check .` check lint and formatting.
- `python3 -m antispam` starts polling with exported environment variables.
- `docker compose up -d --build` builds and starts the bot using `.env`.

## Coding Style and Naming

Use four spaces, type hints, `snake_case` for modules and functions, `PascalCase` for classes, and `UPPER_CASE` for constants. Follow the 100-character line length in `pyproject.toml`. Run `ruff format .` to apply formatting. Write code comments in English.

## Testing Guidelines

Use `unittest.TestCase` in `tests/test_*.py` with methods named `test_<behavior>`. No numeric coverage target is configured. Add regression tests for changed behavior using synthetic updates and temporary databases. HTTP tests use loopback and may skip when sockets are unavailable.

Preserve one profile review and at most five message reviews per membership. Test duplicate updates, restarts, and the sixth-message cutoff. A failed message review consumes its slot and must never trigger moderation.

## Configuration and Privacy

Copy `.env.example` to `.env` for initial setup. Follow [local setup](docs/en/setup.md) to export variables for Python. Set both `SPAM_ACTION=log` and `PROFILE_ACTION=log`. Restrict `ALLOWED_CHAT_IDS` to a test group. Log mode still sends evidence to the provider. Keep credentials, databases, and real member content out of Git.

## Commits and Pull Requests

Use English Conventional Commits such as `feat: support a new decision provider` or `test: cover duplicate joins`. In pull requests, describe the behavior change, link relevant issues, and report checks run or skipped. Update both `docs/en/` and `docs/zh-CN/` for user-facing changes. Keep both READMEs brief.
