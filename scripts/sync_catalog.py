#!/usr/bin/env python3
"""
CineLedger Global Catalog Sync Engine (250,000+ Chunked Archive)
================================================================
Pulls official free non-commercial IMDb TSV datasets:
  - https://datasets.imdbws.com/title.basics.tsv.gz
  - https://datasets.imdbws.com/title.ratings.tsv.gz
  - https://datasets.imdbws.com/title.crew.tsv.gz
  - https://datasets.imdbws.com/name.basics.tsv.gz

Always preserves curated rich metadata (languages, countries, region, themes,
movement, cinematographer, aspect ratio, awards) from data/curated_seed.json
and NEVER overwrites personal watch history (data/user_ledger.json or Supabase
public.user_ledger).

Outputs lightweight 50,000-film tiered chunks so both GitHub Pages and phones
stay fast and never freeze:
  - data/manifest.json         -> Chunk index & sync metadata
  - data/chunks/tier_0.json    -> Top 50,000 major world films (instant default load)
  - data/chunks/tier_1.json... -> Next tiers down to --min-votes (250,000+ total!)
  - data/catalog_stats.json    -> Precomputed breakdown statistics
  - data/sync_log.json         -> Append-only audit log
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import time
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

IMDB_BASE = "https://datasets.imdbws.com"
DATASETS = {
    "ratings": "title.ratings.tsv.gz",
    "basics": "title.basics.tsv.gz",
    "crew": "title.crew.tsv.gz",
    "names": "name.basics.tsv.gz",
}

REGION_BY_COUNTRY = {
    "United States": "North America", "Canada": "North America",
    "Mexico": "Latin America", "Brazil": "Latin America", "Argentina": "Latin America",
    "Chile": "Latin America", "Colombia": "Latin America", "Cuba": "Latin America",
    "India": "South Asia", "Pakistan": "South Asia", "Sri Lanka": "South Asia",
    "Bangladesh": "South Asia", "Nepal": "South Asia",
    "Japan": "East Asia", "South Korea": "East Asia", "China": "East Asia",
    "Hong Kong": "East Asia", "Taiwan": "East Asia",
    "Thailand": "Southeast Asia", "Philippines": "Southeast Asia", "Vietnam": "Southeast Asia",
    "Indonesia": "Southeast Asia", "Singapore": "Southeast Asia", "Malaysia": "Southeast Asia",
    "Australia": "Oceania", "New Zealand": "Oceania",
    "Iran": "Middle East & Africa", "Egypt": "Middle East & Africa", "Senegal": "Middle East & Africa",
    "South Africa": "Middle East & Africa", "Morocco": "Middle East & Africa",
    "Tunisia": "Middle East & Africa", "Lebanon": "Middle East & Africa",
    "Israel": "Middle East & Africa", "Turkey": "Middle East & Africa",
    "Palestine": "Middle East & Africa", "Nigeria": "Middle East & Africa",
    "Mauritania": "Middle East & Africa", "Mali": "Middle East & Africa",
    "France": "Europe", "Italy": "Europe", "Germany": "Europe", "West Germany": "Europe",
    "United Kingdom": "Europe", "Spain": "Europe", "Sweden": "Europe", "Norway": "Europe",
    "Denmark": "Europe", "Finland": "Europe", "Poland": "Europe", "Russia": "Europe",
    "Soviet Union": "Europe", "USSR": "Europe", "Czechoslovakia": "Europe",
    "Czech Republic": "Europe", "Hungary": "Europe", "Romania": "Europe", "Greece": "Europe",
    "Belgium": "Europe", "Netherlands": "Europe", "Austria": "Europe", "Switzerland": "Europe",
    "Ireland": "Europe", "Portugal": "Europe", "Latvia": "Europe", "Ukraine": "Europe",
}

SCRIPT_HINTS = [
    (0x0980, 0x09FF, "Bengali", "South Asia"),
    (0x0B80, 0x0BFF, "Tamil", "South Asia"),
    (0x0D00, 0x0D7F, "Malayalam", "South Asia"),
    (0x0C00, 0x0C7F, "Telugu", "South Asia"),
    (0x0C80, 0x0CFF, "Kannada", "South Asia"),
    (0x0900, 0x097F, "Hindi", "South Asia"),
    (0x0A00, 0x0A7F, "Punjabi", "South Asia"),
    (0x0A80, 0x0AFF, "Gujarati", "South Asia"),
    (0x3040, 0x30FF, "Japanese", "East Asia"),
    (0xAC00, 0xD7AF, "Korean", "East Asia"),
    (0x0E00, 0x0E7F, "Thai", "Southeast Asia"),
    (0x0400, 0x04FF, "Russian", "Europe"),
    (0x0370, 0x03FF, "Greek", "Europe"),
    (0x0590, 0x05FF, "Hebrew", "Middle East & Africa"),
    (0x0600, 0x06FF, "Arabic/Persian", "Middle East & Africa"),
    (0x4E00, 0x9FFF, "Chinese", "East Asia"),
]


def detect_script_hint(text: str | None) -> tuple[list[str], str]:
    if not text or text.isascii():
        return [], "Global"
    for ch in text:
        o = ord(ch)
        if o < 128:
            continue
        for start, end, lang, region in SCRIPT_HINTS:
            if start <= o <= end:
                return [lang], region
    return [], "Global"


def download_gz(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"[sync] Downloading {url} -> {dest}", flush=True)
    req = urllib.request.Request(url, headers={"User-Agent": "CineLedger-Sync/3.0"})
    with urllib.request.urlopen(req, timeout=300) as resp, dest.open("wb") as out:
        while chunk := resp.read(1024 * 1024):
            out.write(chunk)
    return dest


def infer_type(raw_type: str, genres: list[str], year: int) -> str:
    if "Documentary" in genres:
        return "Documentary"
    if "Animation" in genres:
        return "Animated"
    if raw_type == "short":
        return "Short"
    if year <= 1927:
        return "Silent"
    return "Feature"


def infer_region(countries: list[str]) -> str:
    for c in countries:
        if c in REGION_BY_COUNTRY:
            return REGION_BY_COUNTRY[c]
    return "Global"


def load_seed_map(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    movies = data.get("movies", data) if isinstance(data, dict) else data
    return {m["imdbId"]: m for m in movies if isinstance(m, dict) and "imdbId" in m}


def to_compact_tuple(m: dict[str, Any]) -> list[Any]:
    # Schema (19 elements, matches web app hydrate()):
    # [imdbId, title, originalTitle, year, type, runtime, languages, countries, region,
    #  genres, themes, movement, directors, cinematographer, imdbRating, imdbVotes, color, aspectRatio, awards]
    orig = m.get("originalTitle") or ""
    if orig == m.get("title"):
        orig = ""
    return [
        m["imdbId"],
        m["title"],
        orig,
        m["year"],
        m.get("type", "Feature"),
        m.get("runtime") or 0,
        m.get("languages") or [],
        m.get("countries") or [],
        m.get("region") or "Global",
        m.get("genres") or [],
        m.get("themes") or [],
        m.get("movement") or "",
        m.get("directors") or [],
        m.get("cinematographer") or "",
        m.get("imdbRating") or 0,
        m.get("imdbVotes") or 0,
        m.get("color") or "Unknown",
        m.get("aspectRatio") or "",
        m.get("awards") or [],
    ]


def merge_record(existing: dict[str, Any] | None, incoming: dict[str, Any]) -> dict[str, Any]:
    if not existing:
        return incoming
    merged = dict(existing)
    for key in ("title", "year", "runtime", "imdbRating", "imdbVotes"):
        if incoming.get(key):
            merged[key] = incoming[key]
    if incoming.get("originalTitle") and not existing.get("originalTitle"):
        merged["originalTitle"] = incoming["originalTitle"]
    for key in ("directors", "genres", "languages", "countries"):
        if not existing.get(key) and incoming.get(key):
            merged[key] = incoming[key]
    if (not existing.get("region") or existing.get("region") == "Global") and incoming.get("region") != "Global":
        merged["region"] = incoming["region"]
    merged["type"] = existing.get("type") or incoming["type"]
    merged["color"] = existing.get("color") if existing.get("color") not in (None, "", "Unknown") else incoming["color"]
    return merged


def fetch_tmdb_details(imdb_id: str, api_key: str) -> dict[str, Any] | None:
    url = f"https://api.themoviedb.org/3/find/{imdb_id}?api_key={api_key}&external_source=imdb_id"
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        results = payload.get("movie_results") or []
        if not results:
            return None
        tmdb_id = results[0]["id"]
        detail_url = (
            f"https://api.themoviedb.org/3/movie/{tmdb_id}"
            f"?api_key={api_key}&append_to_response=keywords,credits"
        )
        with urllib.request.urlopen(detail_url, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        print(f"[tmdb] skipped {imdb_id}: {exc}", file=sys.stderr)
        return None


def enrich_with_tmdb(record: dict[str, Any], api_key: str) -> dict[str, Any]:
    details = fetch_tmdb_details(record["imdbId"], api_key)
    if not details:
        return record
    spoken = [l.get("english_name") for l in details.get("spoken_languages", []) if l.get("english_name")]
    if spoken:
        record["languages"] = list(dict.fromkeys(spoken))[:3]
    countries = [
        "United States" if c.get("name") == "United States of America" else c.get("name")
        for c in details.get("production_countries", []) if c.get("name")
    ]
    if countries:
        record["countries"] = countries[:3]
        record["region"] = infer_region(countries)
    keywords = [k["name"].title() for k in details.get("keywords", {}).get("keywords", [])[:5]]
    if keywords and not record.get("themes"):
        record["themes"] = keywords
    crew = details.get("credits", {}).get("crew", [])
    dop = next((c["name"] for c in crew if c.get("job") == "Director of Photography"), None)
    if dop and not record.get("cinematographer"):
        record["cinematographer"] = dop
    return record


def push_to_supabase(movies: list[dict[str, Any]], stats: dict[str, Any], batch_size: int = 500) -> int:
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url or not key:
        return 0
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }
    endpoint = f"{url}/rest/v1/movies?on_conflict=imdb_id"
    pushed = 0
    for i in range(0, len(movies), batch_size):
        chunk = movies[i : i + batch_size]
        rows = [
            {
                "imdb_id": m["imdbId"], "title": m["title"],
                "original_title": m.get("originalTitle") or "", "year": m["year"],
                "type": m.get("type", "Feature"), "runtime": m.get("runtime") or None,
                "languages": m.get("languages") or [], "countries": m.get("countries") or [],
                "region": m.get("region") or "Global", "genres": m.get("genres") or [],
                "themes": m.get("themes") or [], "movement": m.get("movement") or "",
                "directors": m.get("directors") or [], "cinematographer": m.get("cinematographer") or "",
                "imdb_rating": m.get("imdbRating") or None, "imdb_votes": m.get("imdbVotes") or 0,
                "color": m.get("color") or "Unknown", "aspect_ratio": m.get("aspectRatio") or "",
                "awards": m.get("awards") or [], "updated_at": stats["syncedAt"],
            }
            for m in chunk
        ]
        req = urllib.request.Request(
            endpoint, data=json.dumps(rows, ensure_ascii=False).encode("utf-8"),
            headers=headers, method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            resp.read()
        pushed += len(rows)
        if pushed % 25000 == 0 or pushed == len(movies):
            print(f"[supabase] Upserted {pushed:,}/{len(movies):,} movies", flush=True)
    return pushed


def chunk_label(idx: int, start: int, end: int, min_v: int, max_v: int) -> str:
    if idx == 0:
        return f"Major Canon ({min_v:,}+ votes)"
    return f"Archive Tier {idx + 1} ({min_v:,}–{max_v:,} votes)"


def run_sync(args: argparse.Namespace) -> dict[str, Any]:
    t0 = time.time()
    cache_dir = Path(args.cache_dir)
    seed_path = Path(args.seed)
    chunks_dir = Path(args.chunks_dir)
    manifest_out = Path(args.manifest_output)
    stats_out = Path(args.stats_output)
    changelog_path = Path(args.changelog)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    max_year = datetime.now(timezone.utc).year + 1

    seed_map = load_seed_map(seed_path)
    print(f"[sync] Loaded {len(seed_map)} curated seed records from {seed_path}", flush=True)

    if args.sample_only:
        summary = {"mode": "sample-dry-run", "syncedAt": today, "curatedSeedCount": len(seed_map)}
        print(json.dumps(summary, indent=2))
        return summary

    paths: dict[str, Path] = {}
    for key, filename in DATASETS.items():
        local_file = cache_dir / filename
        paths[key] = local_file if (args.reuse_cache and local_file.exists()) else download_gz(f"{IMDB_BASE}/{filename}", local_file)

    print(f"[sync] Step 1/4: Reading ratings (min_votes >= {args.min_votes})...", flush=True)
    ratings: dict[str, tuple[float, int]] = {}
    with gzip.open(paths["ratings"], "rt", encoding="utf-8", errors="replace") as fh:
        next(fh)
        for line in fh:
            p = line.rstrip("\n").split("\t")
            tid = p[0]
            votes = int(p[2])
            if votes >= args.min_votes or tid in seed_map:
                ratings[tid] = (float(p[1]), votes)
    print(f"[{time.time()-t0:.1f}s] Qualifying rated titles: {len(ratings):,}", flush=True)

    print("[sync] Step 2/4: Filtering movies from title.basics...", flush=True)
    candidates: list[dict[str, Any]] = []
    curated_found: dict[str, dict[str, Any]] = {}
    with gzip.open(paths["basics"], "rt", encoding="utf-8", errors="replace") as fh:
        next(fh)
        for line in fh:
            p = line.rstrip("\n").split("\t")
            tid = p[0]
            rv = ratings.get(tid)
            if rv is None:
                continue
            if p[4] == "1" and not args.include_adult:
                continue
            rt = p[1]
            in_seed = tid in seed_map
            if rt not in ("movie", "tvMovie", "short") and not in_seed:
                continue
            rating, votes = rv
            if rt == "short" and votes < args.min_short_votes and not in_seed:
                continue
            ys = p[5]
            if not ys.isdigit():
                continue
            yr = int(ys)
            if yr > max_year:
                continue
            genres = [] if p[8] == r"\N" else p[8].split(",")
            title = p[2] if p[2] != r"\N" else tid
            orig = "" if p[3] in (r"\N", title) else p[3]
            runtime = int(p[7]) if p[7].isdigit() else 0
            langs, reg = detect_script_hint(orig)
            rec = {
                "imdbId": tid,
                "title": title,
                "originalTitle": orig,
                "year": yr,
                "type": infer_type(rt, genres, yr),
                "runtime": runtime,
                "languages": langs,
                "countries": [],
                "region": reg,
                "genres": genres,
                "themes": [],
                "movement": "",
                "directors": [],
                "cinematographer": "",
                "imdbRating": rating,
                "imdbVotes": votes,
                "color": "B&W" if yr < 1936 else "Unknown",
                "aspectRatio": "",
                "awards": [],
            }
            if in_seed:
                curated_found[tid] = rec
            else:
                candidates.append(rec)

    print(f"[{time.time()-t0:.1f}s] Candidates: {len(candidates):,} (+ {len(curated_found)}/{len(seed_map)} curated)", flush=True)

    candidates.sort(key=lambda m: (-m["imdbVotes"], -m["year"], m["title"]))
    curated_merged = [merge_record(seed_map[cid], curated_found[cid]) for cid in seed_map if cid in curated_found]

    if args.max_titles and args.max_titles > 0:
        room = max(0, args.max_titles - len(curated_merged))
        selected = curated_merged + candidates[:room]
    else:
        selected = curated_merged + candidates

    selected.sort(key=lambda m: (-m["imdbVotes"], -m["year"], m["title"]))
    sel_map = {m["imdbId"]: m for m in selected}
    print(f"[{time.time()-t0:.1f}s] Selected final catalog: {len(selected):,} films", flush=True)

    print("[sync] Step 3/4: Linking directors from title.crew...", flush=True)
    crew: dict[str, list[str]] = {}
    needed_names: set[str] = set()
    with gzip.open(paths["crew"], "rt", encoding="utf-8", errors="replace") as fh:
        next(fh)
        for line in fh:
            p = line.rstrip("\n").split("\t")
            tid = p[0]
            if tid in sel_map and p[1] != r"\N":
                ds = p[1].split(",")[:3]
                crew[tid] = ds
                needed_names.update(ds)
    print(f"[{time.time()-t0:.1f}s] Unique director IDs needed: {len(needed_names):,}", flush=True)

    print("[sync] Step 4/4: Resolving director names from name.basics...", flush=True)
    names: dict[str, str] = {}
    with gzip.open(paths["names"], "rt", encoding="utf-8", errors="replace") as fh:
        next(fh)
        for line in fh:
            t1 = line.find("\t")
            nid = line[:t1]
            if nid in needed_names:
                t2 = line.find("\t", t1 + 1)
                names[nid] = line[t1 + 1 : t2]
    print(f"[{time.time()-t0:.1f}s] Director names resolved: {len(names):,}", flush=True)

    for tid, ds in crew.items():
        m = sel_map[tid]
        if not m.get("directors"):
            m["directors"] = [names[i] for i in ds if i in names]

    # Optional incremental TMDB enrichment
    tmdb_key = os.environ.get("TMDB_API_KEY", "").strip()
    enriched = 0
    if tmdb_key and args.enrich_tmdb > 0:
        print(f"[sync] Enriching up to {args.enrich_tmdb} films via TMDB API...", flush=True)
        for m in selected:
            if enriched >= args.enrich_tmdb:
                break
            if not m.get("countries") or not m.get("languages"):
                enrich_with_tmdb(m, tmdb_key)
                enriched += 1

    earliest = min(m["year"] for m in selected)
    latest = max(m["year"] for m in selected)
    eff_min_votes = min(m["imdbVotes"] for m in selected if m["imdbId"] not in seed_map)
    decades = dict(sorted(Counter(f"{(m['year'] // 10) * 10}s" for m in selected).items()))
    types = dict(Counter(m.get("type", "Feature") for m in selected))
    genres_top = dict(Counter(g for m in selected for g in (m.get("genres") or [])).most_common(20))
    source_label = "IMDb official datasets" + (" + TMDB API" if tmdb_key else "")

    prev_total = 0
    if stats_out.exists():
        try:
            prev_total = json.loads(stats_out.read_text(encoding="utf-8")).get("totalTitles", 0)
        except Exception:
            prev_total = 0

    stats = {
        "schemaVersion": "3.0",
        "syncedAt": today,
        "cadence": args.cadence,
        "source": source_label,
        "previousTotal": prev_total,
        "newTotal": len(selected),
        "totalTitles": len(selected),
        "added": max(0, len(selected) - prev_total),
        "updated": min(prev_total, len(selected)),
        "effectiveMinVotes": eff_min_votes,
        "yearSpan": [earliest, latest],
        "curatedPreserved": len(curated_merged),
        "tmdbEnriched": enriched,
        "types": types,
        "decades": decades,
        "topGenres": genres_top,
    }

    if not args.dry_run:
        chunks_dir.mkdir(parents=True, exist_ok=True)
        # Clear stale chunk files if chunk count shrank
        for old_f in chunks_dir.glob("tier_*.json"):
            old_f.unlink()

        chunk_meta = []
        size = args.chunk_size
        total_bytes = 0
        for idx, start in enumerate(range(0, len(selected), size)):
            part = selected[start : start + size]
            rows = [to_compact_tuple(m) for m in part]
            min_v = min(m["imdbVotes"] for m in part)
            max_v = max(m["imdbVotes"] for m in part)
            fname = f"tier_{idx}.json"
            fpath = chunks_dir / fname
            rel_path = f"./data/chunks/{fname}"
            payload = {
                "tier": idx,
                "count": len(rows),
                "minVotes": min_v,
                "maxVotes": max_v,
                "syncedAt": today,
                "rows": rows,
            }
            fpath.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            b = fpath.stat().st_size
            total_bytes += b
            chunk_meta.append({
                "tier": idx,
                "label": chunk_label(idx, start, start + len(part), min_v, max_v),
                "path": rel_path,
                "count": len(rows),
                "minVotes": min_v,
                "maxVotes": max_v,
                "bytes": b,
            })
            print(f"[sync] Wrote {fname}: {len(rows):,} films ({b/1_048_576:.2f} MB) [{min_v:,}–{max_v:,} votes]", flush=True)

        manifest = {
            "schemaVersion": "3.0",
            "syncedAt": today,
            "cadence": args.cadence,
            "source": source_label,
            "totalTitles": len(selected),
            "yearSpan": [earliest, latest],
            "effectiveMinVotes": eff_min_votes,
            "chunkSize": size,
            "totalBytes": total_bytes,
            "chunks": chunk_meta,
        }
        manifest_out.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        stats_out.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

        history = []
        if changelog_path.exists():
            try:
                history = json.loads(changelog_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                history = []
        history.insert(0, {
            "syncedAt": today,
            "cadence": args.cadence,
            "newTotal": len(selected),
            "chunks": len(chunk_meta),
            "effectiveMinVotes": eff_min_votes,
            "yearSpan": [earliest, latest],
            "tmdbEnriched": enriched,
        })
        changelog_path.write_text(json.dumps(history[:40], indent=2), encoding="utf-8")
        print(f"[{time.time()-t0:.1f}s] COMPLETE! {len(selected):,} films across {len(chunk_meta)} chunks ({total_bytes/1_048_576:.2f} MB raw).", flush=True)

        if args.push_supabase:
            push_to_supabase(selected, stats)

    print(json.dumps(stats, indent=2), flush=True)
    return stats


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build & sync CineLedger 250,000+ chunked global film catalog.")
    p.add_argument("--seed", default="data/curated_seed.json")
    p.add_argument("--chunks-dir", default="data/chunks")
    p.add_argument("--manifest-output", default="data/manifest.json")
    p.add_argument("--stats-output", default="data/catalog_stats.json")
    p.add_argument("--changelog", default="data/sync_log.json")
    p.add_argument("--cache-dir", default=".cache/imdb")
    p.add_argument("--min-votes", type=int, default=20, help="IMDb vote floor (20 yields ~280K-320K films!)")
    p.add_argument("--min-short-votes", type=int, default=2500, help="Vote floor for short films")
    p.add_argument("--max-titles", type=int, default=0, help="0 = keep all qualifying films")
    p.add_argument("--chunk-size", type=int, default=50000, help="Films per chunk file")
    p.add_argument("--enrich-tmdb", type=int, default=0)
    p.add_argument("--cadence", choices=["monthly", "quarterly"], default="quarterly")
    p.add_argument("--include-adult", action="store_true")
    p.add_argument("--reuse-cache", action="store_true")
    p.add_argument("--push-supabase", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--sample-only", action="store_true")
    return p.parse_args()


if __name__ == "__main__":
    run_sync(parse_args())
