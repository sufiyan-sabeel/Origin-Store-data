# Notice

Origin Store is an independent product. Its client and this catalog were forked from the
Orion Store project, which is licensed under the GNU General Public License v3.0.

## Upstream projects

- **Orion Store** (Android client) — https://github.com/RookieEnough/Orion-Store — GPL-3.0
- **Orion Data** (catalog) — https://github.com/RookieEnough/Orion-Data — GPL-3.0

Copyright in the upstream code, catalog data and scripts remains with the Orion Store
authors and contributors. This repository does not claim authorship of that work.

## What Origin Store adds

- the Origin Store product identity, launcher icon and Material 3 palette
- `com.origin.store` as the application id, and the `originstore://` deep-link scheme
- catalog endpoints, configuration and validation workflows for this repository
- the Origin Verify report surface and its honesty model
- catalog repairs recorded in `docs/CATALOG_NOTES.md`
- Origin Originals entries with package names, versions and SHA-256 values read from the
  APKs their projects actually publish

## Third-party data

Each catalog entry names the project it belongs to and links to that project's own release
page. APK files are not hosted here. Icons, screenshots and descriptions remain the property
of their respective projects.

## License

GPL-3.0. See `LICENSE`.
