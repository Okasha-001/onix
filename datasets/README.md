# ONIX Local Dataset Manifest

Local dataset search only runs against files declared in `sources_manifest.json`
with `authorized: true`.

Example:

```json
{
  "datasets": {
    "public_contacts.csv": {
      "name": "Public event contacts export",
      "authorized": true,
      "category": "case_data",
      "license": "internal authorized use",
      "source_url": "https://example.com/provenance"
    }
  }
}
```

Use this for public, consented, internal, or otherwise legally authorized data.
Do not add stolen or leaked personal datasets.
Do not automate account-recovery prompts, private endpoints, CAPTCHA bypass, or
anti-scraping evasion from this project. Use public APIs, licensed providers,
and authorized local datasets with documented provenance.

Included safe datasets:

- `authorized_egypt_demo_contacts.csv` is synthetic demo data with reserved
  `example.com` emails, useful for testing exact email lookup.
- `egypt_public_sources_catalog.json` is a searchable catalog of public Egypt
  OSINT/open-data sources. It is metadata about sources, not private personal
  data.
- `account_discovery_sources.json` catalogs exact-email evidence sources and
  username/manual-review sources. Platforms such as TikTok, Instagram, X,
  Facebook, and LinkedIn are treated as username leads unless direct public
  evidence links the account to the email.

To enable a real licensed dataset, add it to `sources_manifest.json` with
`authorized: true`, a license/provenance note, and `redact_pii: true` unless
you have a documented lawful basis to show full records in the UI.
