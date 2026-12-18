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


def fetch_wwr_programming():
    feed = feedparser.parse("https://weworkremotely.com/categories/remote-programming-jobs.rss")
    for e in feed.entries:
        if matches(e.get("title", "") + e.get("summary", "")):
            yield e.link, f"{e.title} (We Work Remotely)"


def fetch_jobicy():
    url = "https://jobicy.com/api/v2/remote-jobs?count=50&tag=flutter"
    for j in requests.get(url, headers=HEADERS, timeout=20).json().get("jobs", []):
        yield j["url"], f"{j.get('jobTitle')} at {j.get('companyName')} (Jobicy)"


def fetch_arbeitnow():
    data = requests.get("https://www.arbeitnow.com/api/job-board-api", headers=HEADERS, timeout=20).json()
    for j in data.get("data", []):
        blob = f"{j.get('title', '')} {' '.join(j.get('tags', []))}"
        if matches(blob):
            yield j["url"], f"{j['title']} at {j.get('company_name')} (Arbeitnow)"


def fetch_workingnomads():
    data = requests.get("https://www.workingnomads.com/api/exposed_jobs/", headers=HEADERS, timeout=20).json()
    for j in data:
        blob = f"{j.get('title', '')} {j.get('tags', '')}"
        if matches(blob):
            yield j["url"], f"{j.get('title')} at {j.get('company_name')} (Working Nomads)"


def fetch_himalayas():
    data = requests.get("https://himalayas.app/jobs/api?limit=100", headers=HEADERS, timeout=20).json()
    for j in data.get("jobs", []):
        blob = f"{j.get('title', '')} {' '.join(j.get('categories', []) or [])}"
        link = j.get("applicationLink") or j.get("guid")
        if link and matches(blob):
            yield link, f"{j.get('title')} at {j.get('companyName')} (Himalayas)"


def fetch_hn_hiring():
    url = "https://hn.algolia.com/api/v1/search_by_date?query=flutter&tags=comment,ask_hn&hitsPerPage=30"
    for h in requests.get(url, headers=HEADERS, timeout=20).json().get("hits", []):
        text = (h.get("comment_text") or "")[:100].replace("\n", " ")
        if "hiring" in (h.get("story_title") or "").lower():
            yield (f"https://news.ycombinator.com/item?id={h['objectID']}",
                   f"HN Who's Hiring: {text}... (Hacker News)")


SOURCES = [
    fetch_remoteok, fetch_wwr, fetch_wwr_programming, fetch_remotive, fetch_jobicy,
    fetch_arbeitnow, fetch_workingnomads, fetch_himalayas, fetch_hn_hiring,
]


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
        send(f"✅ Job watcher is live. Here are the {len(found)} current Flutter jobs "
             "(each line shows its source). From now on you'll only get new ones.")
        for url, title in found.items():
            send(f"📌 {title}\n{url}")
    else:
        for url, title in new.items():
            send(f"🆕 {title}\n{url}")

    seen.update(found.keys())
    json.dump(sorted(seen), open(SEEN_FILE, "w"), indent=2)
    print(f"Found {len(found)} matching, {len(new)} new.")


if __name__ == "__main__":
    main()
