# Contributing to AgentBridge

- Use [GitHub Issues](https://github.com/djubg/AgentBridge/issues) for bugs and feature requests. For a bug, include the AgentBridge version, Windows version, AI client and version, and steps to reproduce with a test folder.
- Report security issues through the private channel in the [security policy](SECURITY.md).
- For code changes, run the Windows tests below and describe the behavior you verified. Use placeholder paths and remove credentials from any examples or logs.

Run these commands from the repository root with Python 3.12 and `uv`.

```powershell
uv sync --locked --python 3.12
uv run --locked python -m unittest discover -s tests -v
```

The [guide](docs/guide.md) covers local builds and the optional test against a locally installed Codex client.
