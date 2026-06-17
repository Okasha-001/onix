# Security Policy

## Reporting a vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, use GitHub's private vulnerability reporting:

> Go to the repository's **Security** tab → **Report a vulnerability**.

This opens a private advisory visible only to the maintainers. Please include:

- a description of the issue and its impact,
- steps to reproduce (proof-of-concept if possible),
- affected version / commit, and
- any suggested remediation.

We aim to acknowledge reports within a few days and will keep you updated as we
investigate and prepare a fix. Please give us reasonable time to release a fix
before any public disclosure.

## Scope

ONIX is a desktop OSINT tool. Security issues we especially care about:

- **SSRF / request forgery** in the keyless web-fetch and source layers
  (guarded by `core/security/ssrf_guard.py`).
- Path traversal or unsafe file handling on imported data / datasets.
- Leakage of sensitive local case data (the breach hash index, entity
  reputation store) outside the operator's machine.
- Any path that could cause ONIX to **surface plaintext credentials** — this is
  forbidden by design and treated as a high-severity bug.

## Project security guarantees

These are design invariants:

- The local breach index stores **SHA-256 hashes only** and never plaintext.
- ONIX **bundles and downloads no leaked datasets**.
- Outbound web fetches pass through an SSRF guard.

## Responsible & authorized use

ONIX is intended for **authorized** investigations only. Misuse against targets
you are not authorized to investigate may be illegal and is not endorsed by the
project.
