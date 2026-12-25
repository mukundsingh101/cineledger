# CineLedger 50K — Plain-English Setup & Launch Guide

No coding experience required. Follow these steps in order to turn **CineLedger** into a real lifelong movie app on **both your phone and your laptop** — completely free.

---

## Step 1: Put Your Project on GitHub (Free Website + Automatic Updates)

GitHub is simply a free folder in the cloud that also hosts your website for free and runs the automatic monthly/quarterly IMDb updater robot.

1. Go to [github.com](https://github.com) and create a free account.
2. Create a new repository named **`cineledger`** (Public — GitHub Pages is free on public repos).
3. Upload everything inside `/home/antigravity/cineledger/` (except the `.cache` folder, which is already ignored).
4. In your GitHub repository, click **Settings → Pages**:
   - Under **Build and deployment → Source**, pick **Deploy from a branch**.
   - Select Branch: **`main`**, Folder: **`/ (root)`**, and click **Save**.
5. Wait ~1 minute. GitHub gives you a permanent web link like:
   ```text
   https://YOUR-USERNAME.github.io/cineledger/
   ```
6. **Automatic updates are already switched on!**
   - The robot runs automatically on **Jan 1, Apr 1, Jul 1, and Oct 1** to pull fresh IMDb ratings and newly released films.
   - Want **monthly** updates instead? Open `.github/workflows/quarterly-sync.yml` on GitHub and change `'0 4 1 */3 *'` to `'0 4 1 * *'`.

---

## Step 2: Put It on Your Phone Like a Real App

1. Open your `https://YOUR-USERNAME.github.io/cineledger/` link on your phone.
2. **iPhone (Safari):** Tap the **Share** button → **Add to Home Screen** → **Add**.
3. **Android (Chrome):** Tap the **⋮** menu → **Add to Home Screen / Install app**.
4. CineLedger now sits on your home screen, opens full-screen, and caches all 50,000 movies inside your phone so it loads almost instantly.

---

## Step 3 (Optional): Turn On Live Cloud Sync Between Phone & Laptop

Without this step, ticks you make on your laptop stay on your laptop (you can still move them via **Download / Restore `user_ledger.json`**). With free **Supabase**, every tick syncs automatically across all devices.

1. Go to [supabase.com](https://supabase.com) and create a free account.
2. Click **New Project**, name it `cineledger`, choose a region near you (e.g. Mumbai), and set a database password.
3. Wait ~1 minute, then click **SQL Editor → New Query**.
4. Open `supabase/schema.sql` from this folder, copy the entire text, paste it into the SQL Editor, and click **Run**.
5. Click **Project Settings → API** and copy two values:
   - **Project URL** (looks like `https://abcxyz.supabase.co`)
   - **anon public key** (a long string starting with `eyJ...`)
6. Open your CineLedger website on your **laptop** → click **Sync & Import** → paste those two values → type your email + a password → click **Create Account** (confirm the email) → **Sign In**.
7. Do the same **Sign In** once on your **phone**. From then on, ticking a movie on your phone updates your laptop automatically!

---

## Step 4 (Optional): Automatically Fill Countries, Languages, DoPs & Themes

IMDb’s free master file gives all 50,000+ titles, years, directors, genres, runtimes, and ratings — **but not** reliable Country, Original Language, Cinematographer, or Theme Keywords for every film.

To fill those automatically over time for free:
1. Create a free account at [themoviedb.org](https://www.themoviedb.org).
2. Go to **Settings → API** and request a free personal **API Key (v3 auth)**.
3. On GitHub, go to your `cineledger` repo → **Settings → Secrets and variables → Actions → New repository secret**:
   - Name: `TMDB_API_KEY`
   - Value: *(paste your key)*
4. Run **Actions → CineLedger 50K Catalog Auto-Sync → Run workflow**, and set `enrich_tmdb` to `500` or `1000`. Each run fills in more films permanently without erasing anything.

---

## Step 5: Bring Over Your Letterboxd History (10 Seconds)

1. On Letterboxd: **Settings → Data → Export Your Data**.
2. Unzip the download — you’ll see `watched.csv`, `ratings.csv`, `watchlist.csv`, and `diary.csv`.
3. In CineLedger, click **Sync & Import → Choose CSV File** and upload them one by one.
   - Your 0.5–5★ ratings convert automatically to 1–10.
   - Every matching film in the 50,000-movie catalog ticks itself automatically.
   - Any obscure film not in the 50,000 gets added neatly to your personal list.
