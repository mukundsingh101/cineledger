# CineLedger — Global Film Archive (305,955 Films)

A quiet, distraction-free, lifelong repository for cinephiles covering **305,955 global films (`1874–2026`)** — zero social clutter, instant search, progressive chunk loading for phones, Letterboxd CSV import, optional cloud sync (Supabase), and automatic quarterly/monthly refreshes from official IMDb datasets.

**Live App:** [https://mukundsingh101.github.io/cineledger/](https://mukundsingh101.github.io/cineledger/)

> **New to technical tools?** See [`SETUP_GUIDE.md`](SETUP_GUIDE.md) for optional next steps (phone home-screen install, live laptop ↔ phone cloud sync via Supabase, and free TMDB country/language/theme enrichment).

## How the 305,955-Film Archive Stays Fast on Phones

Instead of forcing a single giant download, CineLedger splits the catalog into **7 clean 50,000-film chunks** (`data/chunks/tier_0.json` → `tier_6.json`) indexed by `data/manifest.json`:

- Opens instantaneously with **Tier 1 (Top 50,000 major world films, ~2.1 MB compressed)**.
- Click **`+50,000 More`** or **`Load All 305,955`** anytime inside the app to expand into indie, regional, silent, documentary, and archival cinema — every chunk caches permanently in your browser's `IndexedDB`.
- Your personal diary (watched ticks, 1–10 ratings, deltas, dates, rewatches, formats, custom lists, notes) is stored **separately** so catalog updates never erase your records.

## Breakdown (`2026-12-25` Sync)

- **305,955** unique verified IMDb titles (`1874–2026`, `>= 20` votes + `276/276` curated world-cinema canon)
- **251,567** Feature · **43,916** Documentary · **6,771** Animated · **3,401** Silent · **294** Short · **5** Anthology · **1** Hybrid
- **123,685** unique directors linked
- **43.24 MB** raw across 7 chunks (every chunk ≤ 7.32 MB)

## Automated Updates

[`.github/workflows/quarterly-sync.yml`](.github/workflows/quarterly-sync.yml) runs automatically every quarter (**Jan 1, Apr 1, Jul 1, Oct 1**) via GitHub Actions. Change `'0 4 1 */3 *'` to `'0 4 1 * *'` in that file for monthly updates.
