# Contributing to NextLoom

Thanks for your interest! Bug reports, ideas, translations and pull requests are all welcome.

## Reporting bugs and asking for features

- Search the [existing issues](../../issues) first.
- Use the issue templates: they ask for the details needed to reproduce a problem (NextLoom version, distribution, what you expected and what happened).
- For security problems, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.

## Development setup

The panel is plain Python (aiohttp) and plain JavaScript; there is no build step for the UI.

```bash
git clone https://github.com/furkanndev/NextLoom.git
cd NextLoom
python3 -m unittest discover -s tests
```

Tests that need `aiohttp` are skipped when it is not installed. To run the full suite, use Linux or WSL with `python3-aiohttp` (`sudo apt install python3-aiohttp`).

To try the UI locally, set a password and start the panel with a throwaway data folder:

```bash
export HLP_DATA=/tmp/nextloom-dev HLP_FILES=/tmp/nextloom-dev/files HLP_PORT=8765
python3 server/app.py set-password
python3 server/app.py
```

Then open `http://localhost:8765`. Without Docker, the Services and Apps pages are hidden.

## Guidelines

- **Keep it light.** The server side depends only on `aiohttp`; please do not add dependencies without discussing it first. The UI has no framework and no bundler.
- **Never write server data with `innerHTML`.** Build DOM nodes with the `h()` helper so that names coming from the server cannot inject markup.
- **Ask for the password again** (`F.reauth`) on any new endpoint that changes the system, and validate every name or path against the server's real state.
- **Translations:** UI strings are written in Turkish in the code and translated through the dictionaries in `web/i18n*.js`. When you add a string, add its English entry too; for strings with numbers, add a pattern to `EN_PATTERNS`.
- **Tests:** add a unit test for parsing logic (see `server/*parse.py` and `tests/`) and an API test for new endpoints where practical.
- **Small, focused pull requests** are easier to review. Describe what changed and how you tested it.

## Commit messages

Use a short prefix such as `feat:`, `fix:`, `docs:`, `test:` or `chore:` followed by a summary of the change.

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
