"""Flutter job watcher: checks remote job feeds and sends new matches to Telegram."""
import json
import os
import sys

import feedparser
import requests

TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
KEYWORDS = ("flutter", "dart")
SEEN_FILE = "seen.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (job-watcher)"}


def matches(text):
    text = (text or "").lower()
    return any(k in text for k in KEYWORDS)


def fetch_remoteok():
    data = requests.get("https://remoteok.com/api", headers=HEADERS, timeout=20).json()[1:]
    for j in data:
        blob = f"{j.get('position', '')} {' '.join(j.get('tags', []))}"
        if matches(blob):
            yield j["url"], f"{j.get('position')} at {j.get('company')} (RemoteOK)"


def fetch_wwr():
    feed = feedparser.parse("https://weworkremotely.com/remote-jobs.rss")
    for e in feed.entries:
        if matches(e.get("title", "") + e.get("summary", "")):
            yield e.link, f"{e.title} (We Work Remotely)"


def fetch_remotive():
    url = "https://remotive.com/api/remote-jobs?search=flutter"
    data = requests.get(url, headers=HEADERS, timeout=20).json().get("jobs", [])
    for j in data:
        yield j["url"], f"{j['title']} at {j['company_name']} (Remotive)"


SOURCES = [fetch_remoteok, fetch_wwr, fetch_remotive]


def send(text):
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": text, "disable_web_page_preview": "false"},
        timeout=20,
    )
    r.raise_for_status()


def main():
    first_run = not os.path.exists(SEEN_FILE)
    seen = set(json.load(open(SEEN_FILE))) if not first_run else set()

    found = {}
    for source in SOURCES:
        try:
            for url, title in source():
                found[url] = title
        except Exception as exc:  # one broken source should not stop the others
            print(f"[warn] {source.__name__} failed: {exc}", file=sys.stderr)

    new = {u: t for u, t in found.items() if u not in seen}

    if first_run:
        # Don't flood Telegram with old jobs on the very first run.
        send(f"✅ Job watcher is live. Marked {len(found)} existing Flutter jobs as seen. "
             "You'll only get alerts for new ones from now on.")
    else:
        for url, title in new.items():
            send(f"🆕 {title}\n{url}")

    seen.update(found.keys())
    json.dump(sorted(seen), open(SEEN_FILE, "w"), indent=2)
    print(f"Found {len(found)} matching, {len(new)} new.")


if __name__ == "__main__":
    main()
