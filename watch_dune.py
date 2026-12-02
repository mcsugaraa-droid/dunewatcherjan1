#!/usr/bin/env python3
"""
Dune: Part Three IMAX ticket watcher — Cinema City Flora, Prague.

Checks Cinema City's showtime feed for a given date and sends a push
notification to your phone (via ntfy.sh, free, no account) the moment
IMAX screenings of Dune appear. You then open the link and buy normally.

No extra packages needed — standard library only.

Usage:
  python watch_dune.py            # normal check
  python watch_dune.py --test     # send a test notification to your phone

Settings (environment variables, all optional except NTFY_TOPIC):
  NTFY_TOPIC   your secret ntfy topic name, e.g. sugaraa-dune-7f3k9
  WATCH_DATE   date to watch, YYYY-MM-DD        (default 2027-01-01)
  FILM_WORD    word to look for in film title   (default "dune")
  CINEMA_ID    Cinema City cinema ID            (default 1052 = Flora, the IMAX one)
  NEED_IMAX    "1" = only alert for IMAX shows  (default 1)
"""
import json
import os
import sys
import urllib.error
import urllib.request

NTFY_TOPIC = os.getenv("NTFY_TOPIC", "").strip()
WATCH_DATE = os.getenv("WATCH_DATE", "2027-01-01")
FILM_WORD = os.getenv("FILM_WORD", "dune").lower()
CINEMA_ID = os.getenv("CINEMA_ID", "1052")
NEED_IMAX = os.getenv("NEED_IMAX", "1") == "1"

# Same feed the cinemacity.cz website itself calls to draw the programme.
API = (
    "https://www.cinemacity.cz/cz/data-api-service/v1/quickbook/10101/"
    f"film-events/in-cinema/{CINEMA_ID}/at-date/{WATCH_DATE}?attr=&lang=en_GB"
)
PROGRAMME_PAGE = f"https://www.cinemacity.cz/cinemas/flora/{CINEMA_ID}#/buy-tickets-by-cinema?in-cinema={CINEMA_ID}&at={WATCH_DATE}&view-mode=list"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


def fetch_programme():
    req = urllib.request.Request(API, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def notify(title, message, click_url=None, urgent=True):
    if not NTFY_TOPIC:
        print("!! NTFY_TOPIC not set — would have sent:\n", title, "\n", message)
        return
    headers = {
        "Title": title.encode("utf-8"),
        "Priority": "urgent" if urgent else "default",
        "Tags": "rotating_light,movie_camera",
    }
    if click_url:
        headers["Click"] = click_url
    req = urllib.request.Request(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers=headers,
        method="POST",
    )
    urllib.request.urlopen(req, timeout=20).read()
    print("Notification sent.")


def is_imax(event):
    return any("imax" in str(a).lower() for a in event.get("attributeIds", []))


def main():
    if "--test" in sys.argv:
        notify("Dune watcher test", "If you see this, notifications work!", PROGRAMME_PAGE)
        return 0

    try:
        data = fetch_programme()
    except (urllib.error.URLError, json.JSONDecodeError, TimeoutError) as e:
        # Exit with an error so GitHub marks the run red (and emails you).
        print(f"Could not read Cinema City feed: {e}")
        return 1

    body = data.get("body", {}) or {}
    films = body.get("films", []) or []
    events = body.get("events", []) or []

    wanted = {f.get("id"): f.get("name", "") for f in films
              if FILM_WORD in f.get("name", "").lower()}

    print(f"{WATCH_DATE}: {len(films)} films, {len(events)} screenings listed at cinema {CINEMA_ID}.")
    if not wanted:
        print(f"No film matching '{FILM_WORD}' yet. Not on sale — will check again.")
        return 0

    shows = [e for e in events if e.get("filmId") in wanted]
    if NEED_IMAX:
        shows = [e for e in shows if is_imax(e)]

    for e in [e for e in events if e.get("filmId") in wanted]:
        print("  found:", e.get("eventDateTime"), e.get("attributeIds"),
              "SOLD OUT" if e.get("soldOut") else "")

    if not shows:
        print("Film is listed, but no IMAX screenings yet.")
        return 0

    available = [e for e in shows if not e.get("soldOut")]
    lines = []
    for e in sorted(shows, key=lambda x: x.get("eventDateTime", "")):
        time = (e.get("eventDateTime", "") or "")[11:16]
        tags = ", ".join(a for a in e.get("attributeIds", []) if a)
        lines.append(f"{time}  {'SOLD OUT' if e.get('soldOut') else 'AVAILABLE'}  ({tags})")

    film_name = next(iter(wanted.values()))
    link = (available or shows)[0].get("bookingLink") or PROGRAMME_PAGE
    title = (f"{film_name} IMAX tickets ON SALE for {WATCH_DATE}!"
             if available else f"{film_name} IMAX listed for {WATCH_DATE}, but sold out")
    notify(title, "\n".join(lines), link, urgent=bool(available))
    return 0


if __name__ == "__main__":
    sys.exit(main())
