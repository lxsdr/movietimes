# Omaha Showtimes

`fetch.py` runs once a day on GitHub, writes `data.json`, and `index.html` displays it.

## Set it up

1. On github.com, create a new **public** repository. (GitHub Pages on a private repository needs a paid GitHub plan.)
2. Choose **Add file > Upload files** and upload `index.html`, `fetch.py` and `README.md`.
3. Choose **Add file > Create new file**. Type `.github/workflows/update.yml` as the name, paste in the contents of `update.yml`, and commit.
4. Go to **Settings > Secrets and variables > Actions > New repository secret** and add:
   - `SERPAPI_KEY`: your key from serpapi.com
   - `TMDB_KEY`: your TMDB key (for posters, plots and ratings)
5. Go to **Settings > Pages** and set **Source** to **GitHub Actions**.
6. Go to **Actions > Update showtimes > Run workflow**. Run it once; each run uses part of your weekly request allowance.

When the run finishes, your page is at `https://YOUR-USERNAME.github.io/REPOSITORY-NAME/`.

## What to expect

- The script searches each theater every second day, about 165 searches a month. The free SerpApi plan allows 250, so avoid extra manual runs.
- Google usually lists about four days of times, so later dates show "no times yet".
- Times link to the theater's website.
- The **Fetch showtimes** step of each run lists what was found for each theater and the format labels Google used.
- Never put your keys in a file in the repository. Keep them in Secrets.
