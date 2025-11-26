
import os
import requests
import pandas as pd
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, Query

app = FastAPI(title="Landesbanken News Agent", description="Fetches recent news about Landesbanken", version="1.0")

# Prefer environment variable; fallback for local dev only
NEWSAPI_KEY = os.getenv("NEWSAPI_KEY", "2b4b3d6956c9470fab489660ea79bc8b")

KEYWORDS = [
    "Landesbanken", "Landesbank", "LBBW", "BayernLB", "Helaba", "NordLB",
    "HSH Nordbank", "DekaBank", "Landesbank Berlin", "SaarLB",
    "Bremer Landesbank", "Sparkassen-Finanzgruppe"
]

def build_query(keywords):
    q_terms = " OR ".join([f'"{k}"' for k in keywords])
    return f"({q_terms})"

def fetch_news(api_key, query, from_date, to_date, language, page=1, page_size=100):
    url = "https://newsapi.org/v2/everything"
    params = {
        "q": query,
        "from": from_date,
        "to": to_date,
        "language": language,
        "sortBy": "publishedAt",
        "pageSize": page_size,
        "page": page,
        "apiKey": api_key,
    }
    r = requests.get(url, params=params, timeout=20)
    r.raise_for_status()
    return r.json()

@app.get("/landesbanken-news")
def get_landesbanken_news(days: int = Query(14, description="Days back")):
    now_utc = datetime.now(timezone.utc)
    from_date = (now_utc - timedelta(days=days)).strftime("%Y-%m-%d")
    to_date = now_utc.strftime("%Y-%m-%d")
    query = build_query(KEYWORDS)

    articles_all = []
    for lang in ["de", "en"]:
        page = 1
        MAX_PAGES = 10  # sanity ceiling
        while page <= MAX_PAGES:
            data = fetch_news(NEWSAPI_KEY, query, from_date, to_date, language=lang, page=page)
            if data.get("status") != "ok":
                break
            articles = data.get("articles", [])
            if not articles:
                break
            for a in articles:
                articles_all.append({
                    "publishedAt": a.get("publishedAt"),
                    "Source": (a.get("source") or {}).get("name"),
                    "Title": a.get("title"),
                    "Snippet": a.get("description"),
                    "Link": a.get("url"),
                    "Lang": lang
                })
            if len(articles) < 100:
                break
            page += 1

    if not articles_all:
        return {"result": f"No news found for the Landesbanken sector in the last {days} days."}

    df = pd.DataFrame(articles_all)
    dt = pd.to_datetime(df["publishedAt"], utc=True, errors="coerce")
    df["Date"] = dt.dt.tz_convert("Europe/Berlin").dt.strftime("%Y-%m-%d %H:%M")
    df = (
        df.sort_values(by="publishedAt", ascending=False)
          .drop_duplicates(subset=["Title", "Source", "Link"])
          .reset_index(drop=True)
    )
    view_cols = ["Date", "Source", "Title", "Snippet", "Link", "Lang"]
    df_view = df[view_cols]

    try:
        table_md = df_view.to_markdown(index=False)
    except Exception:
        table_md = df_view.to_string(index=False)

    return {"result": table_md}
