# Omaha Showtimes

`fetch.py` runs once a day on GitHub, writes `data.json`, and `index.html` displays it.

## Set it up

1. On github.com, create a new **public** repository. (GitHub Pages on a private repository needs a paid GitHub plan.)
2. Choose **Add file > Upload files** and upload `index.html`, `fetch.py` and `README.md`.
3. Choose **Add file > Create new file**. Type `.github/workflows/update.yml` as the name, paste in the contents of `update.yml`, and commit.
4. Go to **Settings > Secrets and variables > Actions > New repository secret** and add:
   - `SHOWTIMES_TOKEN`: your showtimes-api.com key
   - `TMDB_KEY`: your TMDB key (for posters, plots and ratings)
5. Go to **Settings > Pages** and set **Source** to **GitHub Actions**.
6. Go to **Actions > Update showtimes > Run workflow**. Run it once; each run uses part of your weekly request allowance.

When the run finishes, your page is at `https://YOUR-USERNAME.github.io/REPOSITORY-NAME/`.

## Check the first run

Open the run and read the **Fetch showtimes** step. It lists the theaters found and how many requests each date needs.

- **A date never loads.** If one date needs more than about 20 requests, the Free plan is too small for daily updates.
- **A theater is missing or unwanted.** Missing theaters are not covered by the service, or are outside `RADIUS_KM`. To hide one, add it to `EXCLUDE` in `fetch.py`.
- **A red X.** The message in the log says what failed. GitHub also emails you.

## What to expect

- The first run loads only a few dates. The week fills in over the following days.
- Today and tomorrow refresh most often. Later dates can be several days old, and the page says when they were checked.
- The Free plan has no screen formats, so premium icons (IMAX, Dolby and so on) will not appear.
- The Free plan is for personal, non-commercial use. Its terms do not say whether a public page is allowed, so ask support@showtimes-api.com before sharing the link.
- Never put your keys in a file in the repository. Keep them in Secrets.
