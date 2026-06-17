# Contributing to ONIX

Thanks for your interest in improving ONIX! This guide covers how to set up,
the project's non-negotiable rules, and the conventions we follow.

## The hard rules (never break these)

ONIX has a small set of rules that define the project. PRs that violate them
will not be merged:

1. **100% free & keyless** — no paid APIs, no API keys, no dead trials. Every
   source must hit a real public API or open dataset.
2. **Real data only** — no fabricated, placeholder, or estimated numbers. If a
   source returns nothing, surface that honestly.
3. **Never surface plaintext passwords** — breach sources report *existence*
   only. (Enforced by design — reports render a display-field whitelist.)
4. **No breach-dump bundling** — leak detection is via keyless APIs plus a local
   **hash-only** index the operator populates from data they are authorized to
   hold. ONIX ships and downloads no dumps.
5. **Desktop Python only** — no web servers or web frameworks.
6. **Authorized use only** — features must support lawful, authorized
   investigation, not abuse.

## Development setup

Requires Python 3.10+.

```bash
git clone https://github.com/Okasha-001/onix.git
cd onix
python -m venv venv
venv\Scripts\activate            # Windows  (source venv/bin/activate elsewhere)
pip install -e ".[dev]"          # core + lint tooling
```

Run the app: `python main.py` · Run the CLI: `python -m core.cli capabilities`

## Verifying changes

Keep every source byte-compiling, and smoke-test the app before opening a PR.

```bash
python -m compileall core ui main.py demo.py   # syntax check
python main.py                                  # launch the desktop app
```

To construct Qt pages headlessly (no GUI):

```bash
QT_QPA_PLATFORM=offscreen python -c "..."
```

## Adding a collection source

1. Add the fetch method on `FreeSourceAggregator`
   (`core/collectors/free_source_aggregator.py`).
2. Add a `_gather` lambda in the relevant search-type route.
3. Add an entry to `FreeSourceAggregator.SOURCES`.

## Adding an analysis model

1. New class in a `core/ai/analyzers/*` module.
2. Add it to that module's `ANALYZERS` list.
3. Register the module in `core/ai/analyzers/__init__.py`.
4. Optionally wire it as a pipeline action in
   `pipeline_engine._ACTION_TO_ANALYZER` and the composer list.

Heavy dependencies must be imported lazily and degrade gracefully — a model
whose weights aren't cached must return a clear "not installed" result, never
freeze the app, and never fabricate output.

## Commit & PR conventions

- One focused commit per logical step; use explicit `git add <files>`.
- Write clear, conventional commit messages (`feat:`, `fix:`, `docs:`, …).
- Byte-compile (`python -m compileall core ui`) before committing.
- Open a PR against `main`, describe the change, and reference any issue.
- The CI workflow byte-compiles all sources on every push and pull request.

## Reporting bugs & requesting features

Use the issue templates under **New issue**. For security vulnerabilities,
follow [SECURITY.md](SECURITY.md) instead of opening a public issue.

By contributing, you agree your contributions are licensed under the project's
[Apache 2.0 License](LICENSE).
