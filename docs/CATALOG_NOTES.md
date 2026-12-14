# Catalog notes

The catalog was carried over from Orion Data with its entries intact. Only the following
changes were made, all of them repairs or additions rather than removals:

| Change | Reason |
| --- | --- |
| Entry `Что посмотреть` had an empty `id`; given `chto-posmotret` | An entry without an id cannot be opened, installed or updated by the client |
| Bundles referenced `brave-browser`, `next-player`, `pocketpal`, `termux` | Those ids do not exist in the catalog; remapped to `brave`, `nextplayer`, `com.pocketpalai`, `com.termux` |
| Added `luma-music`, `genz-keyboard`, `memozen` | Origin Originals, with real package names, versions and SHA-256 values read from the published APKs |
| `mirror.json` and `stars.json` are empty objects | The upstream mirror pipeline is not part of this deployment; the client resolves releases live from GitHub instead |
| `config.json` copy rewritten | Upstream text described a different operator, different donations and made safety claims this project does not make |

## Known gaps

- No mirror cache yet. Every app opened for the first time resolves its release from the
  GitHub API. Unauthenticated rate limits apply, and the app surfaces them.
- Origin Originals lists three apps. PlayZen currently publishes a web build and OneFlux has
  no public repository, so neither is listed — inventing a download URL was not an option.
- Star counts are not populated, so sorting by stars is inert until a workflow fills
  `stars.json`.
