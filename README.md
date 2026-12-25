# saubag

[saubag.in](https://saubag.in) shows Indian ethnic wear from 300+ brands in one place. Every product links to the brand's own site.

- **How it works, rules and who owns what:** `HANDOFF.md` (read this first)
- **Settings** (domain, contact email, affiliate links, analytics): `site_config.json`
- **Brands:** the `SOURCES` list in `scraper.py`
- **Refresh now:** Actions > Refresh products and publish site > Run workflow
- **Brand stopped updating?** Open the latest run in Actions and look for `WARNING - no fresh data for`. Its last good products stay up, with the date their price was last checked.
