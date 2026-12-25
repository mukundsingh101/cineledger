-- =============================================================================
-- CineLedger Cloud Database Schema (Supabase / PostgreSQL)
-- =============================================================================
-- Paste this entire file once into:
--   Supabase Dashboard -> SQL Editor -> New Query -> Run
--
-- What this creates:
--   1. public.movies             -> Shared 50,000+ global film catalog (read-only for app users)
--   2. public.user_ledger        -> Your private watched ticks, ratings, dates, notes (RLS protected)
--   3. public.user_lists         -> Your private custom lists (RLS protected)
--   4. public.user_custom_movies -> Films you add manually or import from Letterboxd (RLS protected)
--   5. public.sync_log           -> Monthly / quarterly catalog refresh history
-- =============================================================================

create extension if not exists pg_trgm;

-- 1. Global Movie Catalog
create table if not exists public.movies (
  imdb_id text primary key,
  title text not null,
  original_title text default '',
  year integer not null,
  type text not null default 'Feature',
  runtime integer,
  languages text[] not null default '{}',
  countries text[] not null default '{}',
  region text not null default 'Global',
  genres text[] not null default '{}',
  themes text[] not null default '{}',
  movement text default '',
  directors text[] not null default '{}',
  cinematographer text default '',
  imdb_rating numeric(3,1),
  imdb_votes integer not null default 0,
  color text not null default 'Unknown',
  aspect_ratio text default '',
  awards text[] not null default '{}',
  poster_path text default '',
  updated_at date not null default current_date
);

-- Fast indexes for instant filtering & sorting across 50,000 - 500,000+ movies
create index if not exists idx_movies_votes on public.movies (imdb_votes desc);
create index if not exists idx_movies_rating on public.movies (imdb_rating desc nulls last, imdb_votes desc);
create index if not exists idx_movies_year on public.movies (year desc, imdb_votes desc);
create index if not exists idx_movies_type on public.movies (type);
create index if not exists idx_movies_region on public.movies (region);
create index if not exists idx_movies_title_trgm on public.movies using gin (title gin_trgm_ops);
create index if not exists idx_movies_orig_trgm on public.movies using gin (original_title gin_trgm_ops);
create index if not exists idx_movies_genres on public.movies using gin (genres);
create index if not exists idx_movies_themes on public.movies using gin (themes);
create index if not exists idx_movies_languages on public.movies using gin (languages);
create index if not exists idx_movies_countries on public.movies using gin (countries);
create index if not exists idx_movies_directors on public.movies using gin (directors);

alter table public.movies enable row level security;
drop policy if exists "Public catalog read" on public.movies;
create policy "Public catalog read" on public.movies
  for select using (true);

-- 2. Personal Watch Ledger (Strictly Private per Logged-in User)
create table if not exists public.user_ledger (
  user_id uuid not null references auth.users(id) on delete cascade,
  imdb_id text not null,
  status text not null default 'unwatched' check (status in ('unwatched', 'in_progress', 'watched')),
  watchlist boolean not null default false,
  personal_rating integer check (personal_rating between 1 and 10),
  watched_date text default '',
  rewatch_count integer not null default 0,
  format text default '',
  notes text default '',
  lists text[] not null default '{}',
  updated_at timestamptz not null default now(),
  primary key (user_id, imdb_id)
);

create index if not exists idx_ledger_user_status on public.user_ledger (user_id, status);
create index if not exists idx_ledger_user_updated on public.user_ledger (user_id, updated_at desc);

alter table public.user_ledger enable row level security;
drop policy if exists "Users manage own ledger" on public.user_ledger;
create policy "Users manage own ledger" on public.user_ledger
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- 3. Personal Custom Lists
create table if not exists public.user_lists (
  user_id uuid not null references auth.users(id) on delete cascade,
  list_id text not null,
  name text not null,
  description text default '',
  created_at timestamptz not null default now(),
  primary key (user_id, list_id)
);

alter table public.user_lists enable row level security;
drop policy if exists "Users manage own lists" on public.user_lists;
create policy "Users manage own lists" on public.user_lists
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- 4. Personal Custom / Letterboxd-Unmatched Movies
create table if not exists public.user_custom_movies (
  user_id uuid not null references auth.users(id) on delete cascade,
  imdb_id text not null,
  payload jsonb not null,
  created_at timestamptz not null default now(),
  primary key (user_id, imdb_id)
);

alter table public.user_custom_movies enable row level security;
drop policy if exists "Users manage own custom movies" on public.user_custom_movies;
create policy "Users manage own custom movies" on public.user_custom_movies
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- 5. Sync History Log (readable by app, written only by service_role sync job)
create table if not exists public.sync_log (
  id bigserial primary key,
  synced_at timestamptz not null default now(),
  cadence text not null default 'quarterly',
  total_titles integer not null,
  min_votes integer not null default 0,
  added integer not null default 0,
  updated integer not null default 0,
  note text default ''
);

alter table public.sync_log enable row level security;
drop policy if exists "Public sync log read" on public.sync_log;
create policy "Public sync log read" on public.sync_log
  for select using (true);
