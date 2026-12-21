# Contributing

Bug reports and small, focused pull requests are welcome.

## Local setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -v
```

On Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest -v
```

## Guidelines

- Keep changes minimal and avoid adding unnecessary runtime dependencies.
- Run `pytest -v` before opening a pull request.
- Test mobile canvas changes on a real phone browser (iOS Safari and/or Android Chrome) when possible.
