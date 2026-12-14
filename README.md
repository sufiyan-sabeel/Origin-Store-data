# Origin Store Data

The public catalog that [Origin Store](https://github.com/sufiyan-sabeel/Origin-Store) reads at runtime.

No server, no database, no account. The client fetches two static JSON files from this repository over GitHub's CDN, and every listing points at the publisher's own release page.

```
apps.json     every listing: identity, metadata, download URL, optional SHA-256
config.json   store configuration: announcement, modules, FAQ, links
mirror.json   release-mirror cache (currently empty; the client falls back to live resolution)
stars.json    repository star counts (currently empty)
stats.json    generated counts, rebuilt by the maintenance workflow
```

## What is in the catalog

1,918 listings. Every entry keeps its upstream identity: the original repository, package name, developer and release URL. Origin Store does not rehost APKs.

- **Origin Originals** — apps built by the maker of Origin Store, with real package names, versions and SHA-256 values read from the published APKs.
- **Community catalog** — the inherited open-source Android catalog, carried over unchanged except for repairs (see `docs/CATALOG_NOTES.md`).

## Publishing your app

You do not need an Origin Store account.

1. Open **Developer Publishing Center** in the app and fill in the form. It reads your repository, resolves the package name and icon where it can, and produces a validated manifest.
2. Export the manifest, or use the button that opens a pull request against this repository.
3. GitHub authentication is needed to open the pull request — that is GitHub's requirement for writing to a public repository, not an Origin Store account.
4. CI validates the submission. A maintainer then reviews it by hand. **A file that passes validation is not automatically approved.**

Prefer to stay independent? Host your own manifest anywhere public and point the app at its URL. Nothing about publishing requires this repository.

## What validation does and does not do

`scripts/validate_catalog.py` checks structure: required fields, duplicate ids, URL shape, hash format, and that storefront modules only reference apps that exist.

It does not check whether an app is safe. Signature checks, hash checks and threat intelligence are separate, and the client labels them separately. Never read a green check in the app as "malware-free".

## Local use

```bash
python3 scripts/validate_catalog.py    # structure check, same as CI
python3 scripts/build_stats.py         # rebuild stats.json
python3 scripts/check_links.py --limit 50
```

## Repository layout

```
apps.json, config.json, mirror.json, stars.json, stats.json
scripts/            validation, stats, link checking
docs/               data contract, scaling notes, catalog notes
.github/workflows/  validate-catalog, maintenance
client/             reference client model (Kotlin)
workers/            optional aggregation helper
```

## License and attribution

The catalog and these scripts are distributed under **GPL-3.0**, inherited from the upstream project this catalog was forked from: [RookieEnough/Orion-Data](https://github.com/RookieEnough/Orion-Data). Copyright in the inherited catalog data and scripts remains with its original authors. See `NOTICE.md`.

Origin Store is an independent product built on that work. It does not claim authorship of upstream code or data.
