from datetime import datetime, timedelta, timezone
import itertools
import json
import os
import urllib.parse
import urllib.request

UNSPLASH_ACCESS_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "").strip()
OUTPUT_FILE = "wallpapers.json"
MAX_WEEKS = 4

CATEGORIES = [
    {
        "category": "apple",
        "query": "minimalist gradient abstract 3d",
        "per_source": 4,
    },
    {
        "category": "photography",
        "query": "minimalist landscape architecture nature",
        "per_source": 4,
    },
    {
        "category": "oled",
        "query": "dark black minimalist abstract",
        "per_source": 4,
    },
]


def get_current_week_info() -> tuple[str, str]:
    beijing_tz = timezone(timedelta(hours=8))
    now = datetime.now(beijing_tz)
    iso_year, iso_week, _ = now.isocalendar()
    week_id = f"{iso_year}-W{iso_week:02d}"
    week_label = f"{iso_year}年第{iso_week}周"
    return week_id, week_label


def fetch_unsplash(cat_config: dict, week_id: str, week_label: str) -> list[dict]:
    if not UNSPLASH_ACCESS_KEY:
        return []

    params = urllib.parse.urlencode({
        "query": cat_config["query"],
        "orientation": "portrait",
        "order_by": "latest",
        "per_page": cat_config["per_source"],
    })
    url = f"https://api.unsplash.com/search/photos?{params}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Client-ID {UNSPLASH_ACCESS_KEY}",
            "Accept-Version": "v1",
            "User-Agent": "WallpaperHub/1.0",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"[Unsplash] {cat_config['category']} 抓取跳过: {e}")
        return []

    results = []
    for item in data.get("results", []):
        raw_url = item["urls"]["raw"]
        hd_url = f"{raw_url}&auto=format&fit=crop&w=1170&h=2532&q=92"
        desc = item.get("alt_description") or item.get("description") or "Unsplash 精选"
        results.append({
            "title": desc.strip().capitalize()[:24],
            "category": cat_config["category"],
            "source": "Unsplash 精选",
            "image": hd_url,
            "photographer": item["user"]["name"],
            "week_id": week_id,
            "week_label": week_label,
        })
    return results


def fetch_pexels(cat_config: dict, week_id: str, week_label: str) -> list[dict]:
    if not PEXELS_API_KEY:
        return []

    params = urllib.parse.urlencode({
        "query": cat_config["query"],
        "orientation": "portrait",
        "size": "large",
        "per_page": cat_config["per_source"],
    })
    url = f"https://api.pexels.com/v1/search?{params}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": PEXELS_API_KEY,
            "User-Agent": "WallpaperHub/1.0",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"[Pexels] {cat_config['category']} 抓取跳过: {e}")
        return []

    results = []
    for photo in data.get("photos", []):
        original_url = photo["src"]["original"]
        hd_url = f"{original_url}?auto=compress&cs=tinysrgb&w=1170&h=2532&fit=crop"
        alt_text = photo.get("alt") or "Pexels 精选"
        results.append({
            "title": alt_text.strip().capitalize()[:24],
            "category": cat_config["category"],
            "source": "Pexels 精选",
            "image": hd_url,
            "photographer": photo.get("photographer", "Pexels"),
            "week_id": week_id,
            "week_label": week_label,
        })
    return results


def interleave_dedup(list_a: list[dict], list_b: list[dict], existing_urls: set[str]) -> list[dict]:
    merged = []
    for a, b in itertools.zip_longest(list_a, list_b):
        for item in (a, b):
            if item and item["image"] not in existing_urls:
                existing_urls.add(item["image"])
                merged.append(item)
    return merged


def load_existing_wallpapers() -> list[dict]:
    if not os.path.exists(OUTPUT_FILE):
        return []
    try:
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def main():
    if not UNSPLASH_ACCESS_KEY and not PEXELS_API_KEY:
        raise ValueError("请至少配置 UNSPLASH_ACCESS_KEY 或 PEXELS_API_KEY 中的一个环境变量")

    week_id, week_label = get_current_week_info()
    existing_items = load_existing_wallpapers()

    existing_urls = set()
    for item in existing_items:
        item.setdefault("week_id", "2026-W00")
        item.setdefault("week_label", "往期精选")
        existing_urls.add(item["image"])

    new_wallpapers = []
    for cat in CATEGORIES:
        u_items = fetch_unsplash(cat, week_id, week_label)
        p_items = fetch_pexels(cat, week_id, week_label)
        mixed = interleave_dedup(u_items, p_items, existing_urls)
        new_wallpapers.extend(mixed)

    if not new_wallpapers and not existing_items:
        raise RuntimeError("双源均未获取到有效壁纸")

    combined = new_wallpapers + existing_items
    all_weeks = sorted({item["week_id"] for item in combined}, reverse=True)
    kept_weeks = set(all_weeks[:MAX_WEEKS])
    archived_wallpapers = [item for item in combined if item["week_id"] in kept_weeks]

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(archived_wallpapers, f, ensure_ascii=False, indent=2)

    print(f"本周 ({week_label}) 新增 {len(new_wallpapers)} 张，当前共归档 {len(kept_weeks)} 周（总计 {len(archived_wallpapers)} 张）")


if __name__ == "__main__":
    main()
