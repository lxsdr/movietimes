#!/usr/bin/env python3
"""Updates data.json with Omaha showtimes from Google, via SerpApi.
Needs SERPAPI_KEY. TMDB_KEY adds posters, plots, ratings and run times."""
import json, os, re, sys, urllib.request, urllib.parse, urllib.error
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Chicago")
EVERY_DAYS = 2   # 11 theaters every 2nd day is about 165 searches a month (free plan: 250)

# id: (name, search, latitude, longitude, website)
THEATERS = {
 "westroads": ("AMC Westroads 14", "AMC Westroads 14", 41.2674, -96.0687, "https://www.amctheatres.com/movie-theatres/omaha/amc-westroads-14"),
 "bluffs": ("AMC Council Bluffs 17", "AMC Council Bluffs 17", 41.2424, -95.8955, "https://www.amctheatres.com/movie-theatres/omaha/amc-council-bluffs-17"),
 "village": ("Marcus Village Pointe", "Marcus Village Pointe Cinema", 41.2608, -96.1868, "https://www.marcustheatres.com/theatre-locations/village-pointe-cinema-omaha"),
 "majestic": ("Marcus Majestic", "Marcus Majestic Cinema Omaha", 41.2935, -96.1360, "https://www.marcustheatres.com/theatre-locations/majestic-cinema-of-omaha-omaha"),
 "twincreek": ("Marcus Twin Creek", "Marcus Twin Creek Cinema Bellevue", 41.1467, -95.9713, "https://www.marcustheatres.com/theatre-locations/twin-creek-cinema-bellevue"),
 "dundee": ("Film Streams Dundee", "Film Streams Dundee Theater", 41.2598, -95.9897, "https://filmstreams.org"),
 "sokolof": ("Film Streams Ruth Sokolof", "Film Streams Ruth Sokolof Theater", 41.2661, -95.9341, "https://filmstreams.org"),
 "alamo": ("Alamo Drafthouse La Vista", "Alamo Drafthouse La Vista", 41.1793, -96.1155, "https://drafthouse.com/omaha"),
 "aksarben": ("ACX Aksarben Cinema", "ACX Aksarben Cinema", 41.2398, -96.0154, "https://www.acxcinemas.com/aksarben-cinema"),
 "elkhorn": ("ACX Cinema 12+", "ACX Cinema 12 Elkhorn", 41.1959, -96.2359, "https://www.acxcinemas.com/acx-cinema-12"),
 "oakview": ("B&B Omaha Oakview Plaza 14", "B&B Theatres Omaha Oakview Plaza 14", 41.2253, -96.1300, "https://www.bbtheatres.com/omaha14"),
}
# How Google's labels map to the page's premium icons (first match wins).
PREMIUM = [("Dolby Cinema", r"dolby\s*cinema"), ("Dolby Atmos", r"atmos"), ("IMAX", r"imax"),
           ("Grand Screen", r"grand\s*screen"), ("ScreenX", r"screen\s*x"), ("MX4D", r"mx4d"),
           ("ACX Select", r"acx\s*select"), ("UltraScreen", r"ultra\s*screen"), ("InfinityVision", r"infinity")]

class Stop(Exception):
    pass

def read(url):
    with urllib.request.urlopen(url, timeout=60) as res:
        return json.load(res)

def search(query):
    params = {"engine": "google", "q": query, "location": "Omaha, Nebraska, United States",
              "hl": "en", "gl": "us", "api_key": os.environ["SERPAPI_KEY"]}
    try:
        return read("https://serpapi.com/search.json?" + urllib.parse.urlencode(params))
    except urllib.error.HTTPError as e:        # never print the address: it holds the key
        if e.code == 401:
            sys.exit("SerpApi rejected the key. Check the SERPAPI_KEY secret.")
        if e.code == 429:
            raise Stop("the SerpApi search limit was reached")
        raise Stop("SerpApi returned HTTP %d" % e.code)
    except OSError as e:
        raise Stop("could not reach SerpApi (%s)" % type(e).__name__)

def which_day(group, today):
    text = "%s %s" % (group.get("date", ""), group.get("day", ""))
    m = re.search(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})\b", text)
    if m:
        month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split().index(m[1]) + 1
        options = [date(today.year + i, month, int(m[2])) for i in (-1, 0, 1)]
        return min(options, key=lambda d: abs((d - today).days))
    if re.search(r"\btoday\b", text, re.I):
        return today
    if re.search(r"\btomorrow\b", text, re.I):
        return today + timedelta(1)
    return None

def minutes(text):
    m = re.match(r"\s*(\d{1,2}):(\d{2})\s*([ap])", str(text).lower())
    return (int(m[1]) % 12 + (12 if m[3] == "p" else 0)) * 60 + int(m[2]) if m else None

def film_record(title):
    blank = {"title": title, "rating": "", "run": "", "desc": "", "poster": None}
    key = os.environ.get("TMDB_KEY")
    if not key:
        return blank
    name = re.sub(r"\s*\(.*?\)\s*$|:\s*Encore$", "", title)
    try:
        found = read("https://api.themoviedb.org/3/search/movie?" +
                     urllib.parse.urlencode({"api_key": key, "query": name}))["results"]
        if not found:
            return blank
        plain = lambda t: re.sub(r"\W", "", t.lower())
        newest = lambda r: r.get("release_date") or ""
        same = [r for r in found if plain(r.get("title", "")) == plain(name)]
        best = max(same, key=newest) if same else found[0]
        m = read("https://api.themoviedb.org/3/movie/%s?append_to_response=release_dates&api_key=%s" % (best["id"], key))
    except Exception as e:                     # posters are optional
        print("TMDB lookup failed for", title, type(e).__name__)
        return blank
    certs = [r["certification"] for c in m.get("release_dates", {}).get("results", []) if c["iso_3166_1"] == "US"
             for r in c["release_dates"] if r.get("certification")]
    plot = m.get("overview") or ""
    if len(plot) > 170:
        plot = plot[:170].rsplit(" ", 1)[0].rstrip(",;:.") + "\u2026"
    run = m.get("runtime")
    return {"title": title, "rating": certs[0] if certs else "", "run": "%dh %02dm" % divmod(run, 60) if run else "",
            "desc": plot, "poster": m.get("poster_path")}

def main():
    try:
        with open("data.json") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        data = {}
    if data.get("source") != "serpapi":        # start fresh after the old service
        data = {"source": "serpapi"}
    for key in ("days", "films", "fetched"):
        data.setdefault(key, {})
    data["theaters"] = {k: {"name": n, "lat": la, "lng": lo, "url": url} for k, (n, q, la, lo, url) in THEATERS.items()}
    today = datetime.now(TZ).date()
    data["days"] = {d: v for d, v in data["days"].items() if d >= today.isoformat()}

    def save():
        with open("data.json", "w") as fh:
            json.dump(data, fh, separators=(",", ":"))

    cutoff = (today - timedelta(EVERY_DAYS)).isoformat()
    due = [k for k in THEATERS if data["fetched"].get(k, "") <= cutoff]
    labels, searched = set(), 0
    try:
        for tid in due:
            name = THEATERS[tid][0]
            result = search(THEATERS[tid][1])
            searched += 1
            found = {}
            for group in result.get("showtimes") or []:
                day = which_day(group, today)
                if not day or day < today:
                    continue
                for movie in group.get("movies") or []:
                    title = movie.get("name")
                    if not title:
                        continue
                    fid = re.sub(r"\W", "", title.lower())
                    for showing in movie.get("showing") or []:
                        label = showing.get("type") or "Standard"
                        labels.add(label)
                        if re.search(r"\b3-?D\b", label + " " + title, re.I):
                            continue
                        fmt = next((n for n, p in PREMIUM if re.search(p, label, re.I)), "")
                        for t in showing.get("time") or []:
                            if minutes(t) is not None:
                                if fid not in data["films"]:
                                    data["films"][fid] = film_record(title)
                                found.setdefault(day.isoformat(), set()).add((tid, fid, minutes(t), fmt))
            data["fetched"][tid] = today.isoformat()
            for day, rows in found.items():
                entry = data["days"].setdefault(day, {"shows": []})
                entry["at"] = today.isoformat()
                entry["shows"] = [r for r in entry["shows"] if r[0] != tid] + [[t, f, m, None, x] for t, f, m, x in sorted(rows)]
            count = sum(len(rows) for rows in found.values())
            print("%s: %d showtimes on %d date(s)" % (name, count, len(found)) if count else
                  "%s: Google returned no showtimes" % name)
            save()
    except Stop as e:
        print("Stopped early:", e)
    save()
    print("Searches used:", searched, "| Format labels seen:", ", ".join(sorted(labels)) or "none")
    if not due:
        print("Every theater was updated recently, so there was nothing to do.")
    elif not data["days"]:
        sys.exit("No showtimes were saved.")

if __name__ == "__main__":
    main()
