#!/usr/bin/env python3
"""
transhumanism_news.py
Lightweight aggregator for "transhumanism" news using RSS + optional NewsAPI.
Saves JSON and CSV, prints a short summary to console.

Dependencies:
  pip install feedparser requests beautifulsoup4 python-dateutil pandas
"""

import json
import time
import hashlib
from datetime import datetime
from dateutil import parser as date_parser

import feedparser
import requests
from bs4 import BeautifulSoup

try:
    import pandas as pd
except Exception:
    pd = None

# --------- CONFIG ----------
GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q=transhumanism&hl=en-US&gl=US&ceid=US:en"
REDDIT_RSS = "https://www.reddit.com/r/Transhumanism/.rss"
NEWSAPI_KEY = None  # <-- Optional: put your NewsAPI key here as a string
NEWSAPI_QUERY = "transhumanism OR transhumanist OR transhuman OR bionic OR augmentation"
OUTPUT_JSON = "transhumanism_news.json"
OUTPUT_CSV = "transhumanism_news.csv"
MAX_ITEMS = 80
# ---------------------------

def md5(text: str) -> str:
    return hashlib.md5(text.encode('utf-8')).hexdigest()

def fetch_rss(url, user_agent="transhumanism-news-bot/1.0"):
    headers = {"User-Agent": user_agent}
    d = feedparser.parse(requests.get(url, headers=headers).content)
    items = []
    for e in d.entries:
        title = e.get("title", "")
        link = e.get("link", "") or e.get("id", "")
        published = e.get("published") or e.get("updated") or e.get("pubDate") or ""
        summary = e.get("summary", "") or e.get("description", "")
        items.append({
            "source": url,
            "title": title,
            "link": link,
            "published": published,
            "summary": summary
        })
    return items

def fetch_newsapi(api_key, query, page_size=20):
    url = "https://newsapi.org/v2/everything"
    params = {
        "q": query,
        "pageSize": page_size,
        "sortBy": "publishedAt",
        "language": "en",
    }
    headers = {"Authorization": api_key}
    r = requests.get(url, params=params, headers=headers, timeout=15)
    data = r.json()
    items = []
    for a in data.get("articles", []):
        items.append({
            "source": a.get("source", {}).get("name", "NewsAPI"),
            "title": a.get("title"),
            "link": a.get("url"),
            "published": a.get("publishedAt"),
            "summary": a.get("description") or a.get("content") or ""
        })
    return items

def normalize_item(it):
    title = it.get("title") or ""
    link = it.get("link") or it.get("id") or ""
    raw_published = it.get("published") or ""
    pub = ""
    try:
        if raw_published:
            pub_dt = date_parser.parse(raw_published)
            pub = pub_dt.isoformat()
    except Exception:
        pub = ""
    summary = it.get("summary") or ""
    text_for_hash = (title + "|" + link).strip()
    uid = md5(text_for_hash)
    return {
        "uid": uid,
        "title": title.strip(),
        "link": link.strip(),
        "published": pub,
        "summary": BeautifulSoup(summary, "html.parser").get_text().strip()
    }

KEYWORDS = [
    "transhumanism", "transhumanist", "augmentation", "bionic", "cyborg",
    "neural", "brain-computer", "bci", "gene edit", "CRISPR", "biohack",
    "cybernetic", "prosthetic", "upload", "longevity", "anti-aging", "nanotech"
]

def keyword_score(text):
    txt = (text or "").lower()
    score = 0
    for k in KEYWORDS:
        if k in txt:
            score += 1
    return score

def fetch_all():
    items = []
    # 1) Google News RSS
    try:
        items += fetch_rss(GOOGLE_NEWS_RSS)
    except Exception as e:
        print("Google RSS fetch error:", e)

    # 2) Reddit RSS
    try:
        items += fetch_rss(REDDIT_RSS, )
    except Exception as e:
        print("Reddit RSS fetch error:", e)

    # 3) Optional: NewsAPI
    if NEWSAPI_KEY:
        try:
            items += fetch_newsapi(NEWSAPI_KEY, NEWSAPI_QUERY, page_size=30)
        except Exception as e:
            print("NewsAPI fetch error:", e)

    # If we need more sources, add them here (e.g., specific blogs' RSS)
    return items[:MAX_ITEMS]

def dedupe_and_rank(raw_items):
    norm = [normalize_item(i) for i in raw_items]
    seen = {}
    results = []
    for n in norm:
        key = n["uid"]
        if key in seen:
            continue
        seen[key] = True
        # compute score
        score = keyword_score((n["title"] + " " + n["summary"]))
        n["score"] = score
        # fallback published: if none, use now
        if not n["published"]:
            n["published"] = datetime.utcnow().isoformat()
        results.append(n)
    # sort by score desc, then date desc
    results.sort(key=lambda x: (x["score"], x["published"]), reverse=True)
    return results

def short_auto_summary(text, max_sentences=2):
    # Very small heuristic summary: return first N sentences from summary/text
    if not text:
        return ""
    # naive split on .!? (good enough for short description)
    import re
    parts = re.split(r'(?<=[\.\!\?])\s+', text.strip())
    return " ".join(parts[:max_sentences]).strip()

def save_outputs(items):
    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    if pd:
        df = pd.DataFrame(items)
        df.to_csv(OUTPUT_CSV, index=False, encoding="utf-8")
    else:
        # fallback CSV writer
        import csv
        keys = items[0].keys() if items else []
        with open(OUTPUT_CSV, "w", newline='', encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(keys))
            writer.writeheader()
            for it in items:
                writer.writerow(it)

def main():
    print("Fetching transhumanism news sources...")
    raw = fetch_all()
    print(f"Fetched ~{len(raw)} items from sources.")
    items = dedupe_and_rank(raw)

    # Add short summaries
    for it in items:
        it["auto_summary"] = short_auto_summary(it.get("summary") or it.get("title") or "")
        # human-readable date for console (optional)
        try:
            it["published_readable"] = date_parser.parse(it["published"]).strftime("%Y-%m-%d %H:%M")
        except Exception:
            it["published_readable"] = it["published"]

    save_outputs(items)
    print(f"Saved {len(items)} items to {OUTPUT_JSON} and {OUTPUT_CSV} (if pandas installed).")

    # print a small console table
    print("\nTop results (title | source link | score | date):")
    for i, it in enumerate(items[:12], start=1):
        print(f"{i:>2}. [{it['score']}] {it['title']}")
        print(f"     {it['link']} ({it['published_readable']})")
        if it['auto_summary']:
            print(f"     summary: {it['auto_summary']}")
        print("")

if __name__ == "__main__":
    main()
