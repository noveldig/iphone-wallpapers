from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import re
import shutil
import urllib.parse
import urllib.request

OUTPUT_FILE = "wallpapers.json"
CACHE_DIR = "cache"
ENABLE_LOCAL_CACHE = os.environ.get("ENABLE_LOCAL_CACHE", "").strip().lower() in (
    "1",
    "true",
    "yes",
)
MAX_WEEKS = 4

CATEGORIES = [
    {
        "category": "apple",
        "source": "精选极简",
        "query": "minimalist,abstract,3d",
        "pexels_query": "minimalist abstract 3d gradient",
        "limit": 6,
    },
    {
        "category": "photography",
        "source": "精选摄影",
        "query": "nature,mountain,architecture",
        "pexels_query": "minimalist architecture nature mountain",
        "limit": 6,
    },
    {
        "category": "oled",
        "source": "精选纯黑",
        "query": "dark,black,night",
        "pexels_query": "dark black minimalist shadow",
        "limit": 6,
    },
]


def get_current_week_info() -> tuple[str, str]:
    beijing_tz = timezone(timedelta(hours=8))
    now = datetime.now(beijing_tz)
    iso_year, iso_week, _ = now.isocalendar()
    week_id = f"{iso_year}-W{iso_week:02d}"
    week_label = f"{iso_year}年第{iso_week}周"
    return week_id, week_label


def fetch_text(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) "
                "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def maybe_cache_image(photo_id: str, image_url: str, week_id: str) -> str:
    if not ENABLE_LOCAL_CACHE:
        return image_url

    target_dir = os.path.join(CACHE_DIR, week_id)
    os.makedirs(target_dir, exist_ok=True)
    local_path = os.path.join(target_dir, f"{photo_id}.jpg")
    if not os.path.exists(local_path):
        req = urllib.request.Request(
            image_url,
            headers={"User-Agent": "Mozilla/5.0 WallpaperHub/1.0"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            content = resp.read()
        if content:
            with open(local_path, "wb") as f:
                f.write(content)
    return f"./{local_path.replace(os.sep, '/')}"


def cleanup_expired_cache(kept_weeks: set[str]) -> None:
    if not os.path.isdir(CACHE_DIR):
        return

    for entry in os.listdir(CACHE_DIR):
        entry_path = os.path.join(CACHE_DIR, entry)
        if os.path.isdir(entry_path) and entry not in kept_weeks:
            try:
                shutil.rmtree(entry_path)
                print(f"[Cache Cleanup] 已清理过期周缓存目录: {entry_path}")
            except Exception as e:
                print(f"[Cache Cleanup] 清理目录 {entry_path} 失败: {e}")


def extract_pexels_candidates(cat_config: dict) -> list[dict]:
    encoded_q = urllib.parse.quote(cat_config["pexels_query"])
    page_url = f"https://www.pexels.com/search/{encoded_q}/?orientation=portrait"
    try:
        html = fetch_text(page_url)
        print(f"[Pexels Web] {cat_config['category']} 响应长度: {len(html)}")
    except Exception as e:
        print(f"[Pexels Web] {cat_config['category']} 请求失败: {e}")
        return []

    matches = re.findall(
        r"/photo/([a-z0-9\-]+)-(\d{5,10})/", html, flags=re.IGNORECASE
    )
    seen_ids = set()
    candidates = []

    for slug, photo_id in matches:
        if photo_id in seen_ids:
            continue
        seen_ids.add(photo_id)
        title = (slug.replace("-", " ").strip().capitalize() or f"Pexels #{photo_id}")[:28]
        cdn_url = (
            f"https://images.pexels.com/photos/{photo_id}/pexels-photo-{photo_id}.jpeg"
            f"?auto=compress&cs=tinysrgb&w=1170&h=2532&fit=crop"
        )
        candidates.append({
            "id": photo_id,
            "title": title,
            "photographer": "Pexels 创作者",
            "image": cdn_url,
        })

    print(f"[Pexels Web] {cat_config['category']} 解析候选 {len(candidates)} 条")
    return candidates


def build_fallback_candidates(cat_config: dict, week_id: str, needed: int) -> list[dict]:
    """当 Pexels 页面未返回足够条目时，按分类生成带唯一 lock 参数的竖屏图源补齐"""
    tags = urllib.parse.quote(cat_config["query"])
    candidates = []
    for idx in range(needed * 2):
        seed_raw = f"{week_id}-{cat_config['category']}-{idx}"
        short_hash = hashlib.md5(seed_raw.encode("utf-8")).hexdigest()[:8]
        lock_num = int(short_hash, 16) % 90000 + 10000
        img_url = f"https://loremflickr.com/1170/2532/{tags}?lock={lock_num}"
        candidates.append({
            "id": f"{cat_config['category']}-{lock_num}",
            "title": f"{cat_config['source']} #{idx + 1}",
            "photographer": "公开图源",
            "image": img_url,
        })
    return candidates


def collect_category_wallpapers(
    cat_config: dict,
    week_id: str,
    week_label: str,
    existing_urls: set[str],
) -> list[dict]:
    limit = cat_config["limit"]
    raw_candidates = extract_pexels_candidates(cat_config)

    if len(raw_candidates) < limit:
        raw_candidates.extend(
            build_fallback_candidates(cat_config, week_id, limit - len(raw_candidates))
        )

    items = []
    for cand in raw_candidates:
        try:
            final_image = maybe_cache_image(cand["id"], cand["image"], week_id)
        except Exception as e:
            print(f"[Cache] 缓存 {cand['id']} 失败，回退直链: {e}")
            final_image = cand["image"]

        if final_image in existing_urls:
            continue
        existing_urls.add(final_image)

        items.append({
            "id": cand["id"],
            "title": cand["title"],
            "category": cat_config["category"],
            "source": cat_config["source"],
            "photographer": cand["photographer"],
            "image": final_image,
            "week_id": week_id,
            "week_label": week_label,
        })

        if len(items) >= limit:
            break

    print(f"分类 [{cat_config['category']}] 最终入库 {len(items)} 张")
    return items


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
    week_id, week_label = get_current_week_info()
    existing_items = load_existing_wallpapers()

    existing_urls = set()
    for item in existing_items:
        item.setdefault("week_id", "2026-W50")
        item.setdefault("week_label", "往期精选")
        if item.get("image"):
            existing_urls.add(item["image"])

    new_wallpapers = []
    for cat in CATEGORIES:
        new_wallpapers.extend(
            collect_category_wallpapers(cat, week_id, week_label, existing_urls)
        )

    combined = new_wallpapers + existing_items
    all_weeks = sorted({item["week_id"] for item in combined}, reverse=True)
    kept_weeks = set(all_weeks[:MAX_WEEKS])
    archived_wallpapers = [
        item for item in combined if item["week_id"] in kept_weeks
    ]

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(archived_wallpapers, f, ensure_ascii=False, indent=2)

    cleanup_expired_cache(kept_weeks)

    print(
        f"完成：{week_label} 新增 {len(new_wallpapers)} 张，共保留 {len(kept_weeks)} 周（合计 {len(archived_wallpapers)} 张）"
    )


if __name__ == "__main__":
    main()
