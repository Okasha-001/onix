<div align="center">

# ONIX

**Open-Source Intelligence Platform**

A free, keyless, open-source OSINT desktop app focused on *intelligence quality* —
deep, corroborated, multi-source results — not just data collection.

[![CI](https://github.com/Okasha-001/onix/actions/workflows/ci.yml/badge.svg)](https://github.com/Okasha-001/onix/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg)](#install--run)
[![Free & keyless](https://img.shields.io/badge/free%20%C2%B7%20keyless-100%25-success.svg)](#why-onix)

</div>

---

## Why ONIX

Most OSINT tooling either hides behind paid API keys or just dumps raw hits and
leaves you to judge them. ONIX is built on three hard rules:

- **100% free & keyless** — every source hits a real public API or open dataset.
  No paid APIs, no dead "trial" keys, nothing to sign up for.
- **Real data only** — no fabricated numbers or placeholder results. If a source
  has nothing, it says so.
- **Privacy-respecting by design** — ONIX collects only publicly available
  information, never bundles leaked dumps, and never surfaces plaintext
  passwords.

It is a **desktop Python application** (PyQt6) — your investigation stays on your
machine.

## What's inside

| Layer | Count | Notes |
|------:|:------|:------|
| Keyless collection sources | **203** | across 8 search types, queried concurrently |
| Breach / leak sources | **9** | keyless; existence-only, never plaintext |
| Analysis models | **145** | 22 real AI/ML; the rest deterministic extractors, heuristics & graph algorithms |
| Pipeline templates | **35** | ready-made investigation recipes |
| Pipeline actions | **78** | composable building blocks |
| Downloadable open datasets | **44** | Tor exit nodes, CISA KEV, OpenSanctions, … |

> Counts are introspected live from the engine — run
> `python -m core.cli capabilities` to see the full wired map.

## Highlights

- **Depth search (pivoting).** A result that reveals a new identifier
  (email → username → domain → …) automatically triggers bounded follow-up
  searches, so the investigation expands outward from the original target.
- **Honest confidence.** Cross-source corroboration scoring: an identifier
  asserted by a single source is treated as a *lead*, not a conclusion;
  agreement across independent sources raises confidence.
- **Real web fetching, keyless.** DuckDuckGo, Mojeek, Bing and Wikipedia
  (EN/AR) — aggregated and de-duplicated, each best-effort.
- **Arabic-first.** Rule-based Arabic→Latin transliteration (Egyptian-dialect
  bias) so a name is searched in every spelling it appears under online.
- **Entity intelligence.** Wikidata entity profiles with PEP detection and
  official social-account discovery; offline sanctions/PEP screening against an
  operator-supplied open dataset; cross-search **entity reputation** memory.
- **Privacy-preserving breach checks.** A local breach index stores **only
  SHA-256 hashes** — it answers "has this identifier been exposed?" without ever
  holding anyone's data. ONIX ships no breach data and downloads no dumps.
- **Pipelines (blocks of models).** Ready-made templates (YouTube / GitHub
  deep-dives, public social-media collection, image & video forensics,
  email→identity, person due-diligence, sanctions screening, …) plus a visual
  composer to chain your own.
- **145 analysis models, honestly counted.** 22 are real AI/ML (CLIP image
  tagging, Whisper transcription, CAMeL Arabic NLP, sentence-transformer
  semantics, plus locally-trained classifiers); the rest are deterministic
  extractors, rule-based heuristics and graph algorithms — labelled as such, not
  dressed up as AI. Light models run instantly offline; heavy ones are lazy and
  only run when their weights are already cached locally. Run
  `python -m core.cli models --census` for the full breakdown.

## Architecture

ONIX is layered, and every layer is wired together (verify with
`python -m core.cli capabilities`):

| Layer | Responsibility | Examples |
|-------|----------------|----------|
| UI | PyQt6 desktop pages & widgets | `ui/pages`, `ui/widgets` |
| Workers | Background threads (search, pipeline, training) | `ui/workers` |
| Collection | Free keyless sources & aggregator | `core/collectors` |
| Engines | Search, breach, domain, phone, pivot, web | `core/engine` |
| Intelligence | Correlation, reputation, sanctions, pipelines | `core/intelligence` |
| Models | Uniform analyzer registry | `core/ai/analyzers` |
| Data | Local datasets, SQLite, vector store | `core/database`, `datasets` |

## Install & run

Requires **Python 3.10+**.

```bash
git clone https://github.com/Okasha-001/onix.git
cd onix
python -m venv venv
venv\Scripts\activate            # Windows  (use: source venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
python main.py
```

First launch takes ~5–10s (heavy Qt/WebEngine import) — that's normal, not a hang.

Modern packaging metadata also lives in `pyproject.toml`, so an editable install
works too:

```bash
pip install -e .            # core
pip install -e ".[osint]"   # + optional external OSINT tools
pip install -e ".[dev]"     # + lint tooling
onix                        # launches the desktop app
```

### Optional open-source extras

None is required — each just unlocks a model, and ONIX degrades gracefully
without it:

```bash
pip install sentence-transformers     # CLIP image content tagging / semantic search
pip install openai-whisper            # audio/video transcription
pip install camel-tools && camel_data -i defaults   # Arabic NLP
python -m spacy download en_core_web_sm             # English NER
```

## Command line

ONIX also has a headless CLI for scripting and automation:

```bash
python -m core.cli capabilities                 # the full wired capability map
python -m core.cli search <type> <query>        # username/email/person/domain/ip/phone/keyword/crypto (or 'auto')
python -m core.cli breach email <address>        # consolidated, keyless breach report
python -m core.cli models | model <id> <input>   # list / run an analysis model
python -m core.cli data list | data download <id>  # open-data catalog
```

## Screenshots

> _UI screenshots coming soon — a full visual redesign is on the roadmap._

## Roadmap

- Cross-platform installers + GitHub Releases (PyInstaller)
- Fully bilingual (Arabic / English) interface
- Continued UI/UX polish across all pages

## Contributing

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). Please keep
sources byte-compiling (`python -m compileall core ui`) and follow the project's
hard rules (free, keyless, real data only).

## Legal & ethical use

ONIX is for **authorized** investigations only — security research, due
diligence, journalism, and similar lawful work. It collects only
publicly-available information and **does not** download, bundle, or
redistribute leaked datasets. The local breach index stores hashes only.
Respect platform terms of service and the privacy laws of your jurisdiction.
See [SECURITY.md](SECURITY.md) to report a vulnerability.

## License

Licensed under the **Apache License 2.0** — see [LICENSE](LICENSE) and
[NOTICE](NOTICE). You may use, modify, and distribute ONIX freely, including in
commercial settings, provided you preserve attribution and the license notice.

---

> [!CAUTION]
> **Notice — this public release has been intentionally reduced for policy compliance.**
>
> To respect platform Terms of Service and ONIX's strict **keyless / authorized-use**
> rules, the following were **removed** from this repository and are **not** part of
> the public build:
>
> - The **Facebook** collector models (photos, posts).
> - The **Instagram** collector models (comments, links, photos).
> - The **Facebook / Instagram "master scraper" pipelines** — these relied on
>   **logged-in (authenticated) browser sessions**, which violates the keyless rule.
> - Some **social-media collection capabilities** and **bundled local data / caches**.
>
> Because of this, the public version is **weaker in a few areas** than internal
> builds. Everything that remains is **100% free, keyless, and uses only publicly
> available data.**  
