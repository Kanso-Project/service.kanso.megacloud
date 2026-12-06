# `service.kanso.megacloud` Agent Rules (`AGENTS.md`)

- Follow workspace rules in `../AGENTS.md` and `../development.kanso/AGENTS.md`.
- Keep `resources/lib/kanso_megacloud/` strictly pure stdlib (+ optional `xbmcaddon`/`xbmcvfs` lazy import in `keys.py`) with **zero** imports from `plugin.video.kanso` or 3rd-party `script.module.*` packages.
- Preserve backwards-compatible HTTP routes (`GET /get?url=...`, `GET /<xrax>`, `GET /api/mega?url=...`, `GET /health`) for `Goldenfreddy0703/Otaku` and external clients.
- Pass `--no-gpg-sign` on commits and `--no-sign` on tags.
