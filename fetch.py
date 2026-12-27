#!/usr/bin/env python3
"""Updates data.json with Omaha showtimes. Needs SHOWTIMES_TOKEN; TMDB_KEY adds posters and plots."""
import json, os, re, sys, time, math, urllib.request, urllib.parse, urllib.error
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

API = "https://api.showtimes-api.com/v5"
CENTER = (41.2565, -95.9345)
RADIUS_KM = 40
EXCLUDE = re.compile(r"blair", re.I)           # theaters to leave out, by name
BUDGET = int(os.environ.get("BUDGET", "27"))   # requests per run; the Free plan allows 200 a week
TZ = ZoneInfo("America/Chicago")
# Premium formats that may be named in a showtime's auditorium.
NAMED = {"IMAX": r"imax", "Dolby Cinema": r"dolby\s*cinema", "Dolby Atmos": r"atmos", "Grand Screen": r"grand\s*screen",
         "ScreenX": r"screen\s*x", "MX4D": r"mx4d", "ACX Select": r"acx\s*select", "UltraScreen": r"ultra\s*screen",
         "InfinityVision": r"infinity"}

# The service drops chain names from some theaters.
RENAME = {"westroads": "AMC Westroads 14", "council bluffs": "AMC Council Bluffs 17", "majestic": "Marcus Majestic",
          "twin creek": "Marcus Twin Creek", "village pointe": "Marcus Village Pointe",
          "oakview": "B&B Omaha Oakview Plaza 14", "aksarben": "ACX Aksarben Cinema"}
# Premium rooms by theater and screen, for example {("oakview", "Screen 1"): "Grand Screen"}.
SCREENS = {}

class Stop(Exception):
    pass

used = 0

def get(path, params):
    global used
    if used >= BUDGET:
        raise Stop("request budget for this run is used up")
    url = API + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + os.environ["SHOWTIMES_TOKEN"],
                                               "User-Agent": "omaha-showtimes/1.0"})
    for attempt in (1, 2):
        time.sleep(1.1)                        # Free plan: 1 request a second
        used += 1
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                return json.load(res)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                sys.exit("The service rejected the token (HTTP %d). Check the SHOWTIMES_TOKEN secret." % e.code)
            if e.code == 429:
                wait = int(e.headers.get("Retry-After") or 999)
                if wait <= 60 and attempt == 1:
                    time.sleep(wait)
                    continue
                raise Stop("the weekly or per-second limit was reached")
            raise

def pages(path, params, first=None):
    j = first or get(path, params)
    while True:
        yield from j["data"]
        cursor = j["meta"].get("next_cursor")
        if not cursor:
            return
        j = get(path, dict(params, cursor=cursor))

def local(stamp):
    d = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return d.astimezone(TZ) if d.tzinfo else d

def safe(u):
    return u if isinstance(u, str) and u.startswith("https://") else None

def tmdb(tmdb_id):
    key = os.environ.get("TMDB_KEY")
    if not key or not tmdb_id:
        return {}
    url = "https://api.themoviedb.org/3/movie/%s?append_to_response=release_dates&api_key=%s" % (tmdb_id, key)
    try:
        with urllib.request.urlopen(url, timeout=30) as res:
            m = json.load(res)
    except Exception as e:                     # posters are optional
        print("TMDB lookup failed for", tmdb_id, type(e).__name__)
        return {}
    certs = [r["certification"] for c in m.get("release_dates", {}).get("results", []) if c["iso_3166_1"] == "US"
             for r in c["release_dates"] if r.get("certification")]
    plot = m.get("overview") or ""
    if len(plot) > 170:
        plot = plot[:170].rsplit(" ", 1)[0].rstrip(",;:.") + "\u2026"
    return {"poster": m.get("poster_path"), "desc": plot, "rating": certs[0] if certs else "", "runtime": m.get("runtime")}

def film_record(f):
    extra = tmdb(f.get("tmdb_id"))
    us = [r["rating"] for r in f.get("age_ratings") or [] if r.get("country") == "US"]
    run = f.get("runtime") or extra.get("runtime")
    return {"title": f["title"], "rating": us[0] if us else extra.get("rating", ""),
            "run": "%dh %02dm" % divmod(run, 60) if run else "",
            "desc": extra.get("desc", ""), "poster": extra.get("poster")}

def main():
    try:
        with open("data.json") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        data = {}
    for key in ("theaters", "days", "films", "formats"):
        data.setdefault(key, {})
    today = datetime.now(TZ).date()
    window = [(today + timedelta(i)).isoformat() for i in range(8)]
    data["days"] = {d: v for d, v in data["days"].items() if d in window}

    def save():
        with open("data.json", "w") as fh:
            json.dump(data, fh, separators=(",", ":"))

    got = 0
    try:
        stale = data.get("theaters_at", "") < (today - timedelta(7)).isoformat()
        if stale or not data["theaters"]:
            found = pages("/cinemas", {"country": "US", "latitude": CENTER[0], "longitude": CENTER[1],
                                       "radius_km": RADIUS_KM, "per_page": 50})
            theaters = {str(c["id"]): {"name": c["name"], "lat": c["latitude"], "lng": c["longitude"],
                                       "url": safe(c.get("link"))}
                        for c in found if not c.get("closed") and not EXCLUDE.search(c["name"])}
            if not theaters:
                sys.exit("The service returned no theaters near Omaha.")
            data["theaters"], data["theaters_at"] = theaters, today.isoformat()
        for t in data["theaters"].values():
            t["name"] = next((new for part, new in RENAME.items() if part in t["name"].lower()), t["name"])
        ids = ",".join(data["theaters"])

        # Nearer and staler dates go first, so today and tomorrow stay freshest.
        def score(i):
            at = data["days"].get(window[i], {}).get("at")
            age = (today - date.fromisoformat(at)).days if at else 8
            return age / (i + 1)
        for i in sorted(range(8), key=lambda i: (-score(i), i)):
            if score(i) == 0:
                continue
            day, after = window[i], (today + timedelta(i + 1)).isoformat()
            params = {"country": "US", "cinema_id": ids, "from": day + "T00:00:00",
                      "to": after + "T00:00:00", "per_page": 50}
            first = get("/showtimes", params)
            total = first["meta"].get("total_count")
            if total is not None:
                need = max(0, math.ceil(total / 50) - 1)
                print(day, total, "showtimes,", need + 1, "requests")
                if used + need > BUDGET:
                    continue
            shows = list(pages("/showtimes", params, first))

            unknown = {str(x) for s in shows for x in s["film_ids"]} - set(data["films"])
            if unknown:
                for f in pages("/films", {"country": "US", "cinema_id": ids, "per_page": 50}):
                    if str(f["id"]) in unknown:
                        data["films"][str(f["id"])] = film_record(f)
                        unknown.discard(str(f["id"]))
                for fid in sorted(unknown):
                    data["films"][fid] = film_record(get("/films/" + fid, {"country": "US"})["data"])
            # Format names come only with a paid plan; look them up if any appear.
            codes = {c for s in shows for c in s.get("attribute_codes") or []}
            if codes - set(data["formats"]):
                for a in get("/attributes", {})["data"]:
                    data["formats"][a["id"]] = a["title"] if a.get("category") == "format" else ""
                for c in codes:
                    data["formats"].setdefault(c, "")

            rooms = {}
            for s in shows:
                rooms.setdefault(str(s["cinema_id"]), set()).add(str(s.get("auditorium")))
            for t, names in sorted(rooms.items()):
                print("  Auditoriums,", data["theaters"].get(t, {}).get("name", t) + ":", " | ".join(sorted(names)))
            # Which film played on which screen, to work out the premium rooms.
            for tid, theater in data["theaters"].items():
                if not re.search(r"oakview|alamo", theater["name"], re.I):
                    continue
                plan = {}
                for s in sorted(shows, key=lambda s: local(s["starts_at"])):
                    if str(s["cinema_id"]) == tid and s.get("auditorium"):
                        title = data["films"].get(str(s["film_ids"][0]), {}).get("title", "?")
                        plan.setdefault(s["auditorium"], []).append(local(s["starts_at"]).strftime("%H:%M ") + title[:14])
                for room in sorted(plan):
                    print("  Screens,", day, theater["name"], "|", room, "|", "; ".join(plan[room]))
            rows = []
            seen = set()
            for s in shows:
                films = [data["films"].get(str(x)) for x in s["film_ids"]]
                codes = s.get("attribute_codes") or []
                titles = " ".join(f["title"] for f in films if f)
                if not films or not films[0] or "3d" in codes or re.search(r"\b3-?D\b", titles, re.I):
                    continue
                room = str(s.get("auditorium") or "")
                start = local(s["starts_at"])
                if start.date().isoformat() != day:
                    continue
                fmt = ", ".join(data["formats"][c] for c in codes if data["formats"].get(c))
                name = data["theaters"].get(str(s["cinema_id"]), {}).get("name", "").lower()
                fmt = ", ".join([fmt] * bool(fmt) + [v for (part, r), v in SCREENS.items() if part in name and r == room])
                found = [n for n, p in NAMED.items() if re.search(p, room, re.I) and n not in fmt]
                fmt = ", ".join(([fmt] if fmt else []) + found)
                key = (s["cinema_id"], s["film_ids"][0], start.hour, start.minute, fmt)
                if key in seen:                 # same film, time and format in a second room
                    continue
                seen.add(key)
                rows.append([str(s["cinema_id"]), str(s["film_ids"][0]), start.hour * 60 + start.minute,
                             safe(s.get("booking_link")) or safe(s.get("listing_page_link")), fmt])
            data["days"][day] = {"at": today.isoformat(), "shows": rows}
            got += 1
            save()
    except Stop as e:
        print("Stopped early:", e)
    save()
    print("Updated %d date(s) using %d request(s). Theaters: %s" %
          (got, used, ", ".join(sorted(t["name"] for t in data["theaters"].values()))))
    if not got and not data["days"]:
        sys.exit("No showtimes were saved.")

if __name__ == "__main__":
    main()
