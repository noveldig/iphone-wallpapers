from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import shutil
import urllib.parse
import urllib.request

OUTPUT_FILE = "wallpapers.json"
CACHE_DIR = "cache"
SITE_BASE_URL = os.environ.get(
    "SITE_BASE_URL", "https://noveldig.github.io/iphone-wallpapers"
).rstrip("/")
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
        "label": "极简抽象",
        "limit": 6,
    },
    {
        "category": "photography",
        "source": "精选摄影",
        "label": "自然风光",
        "limit": 6,
    },
    {
        "category": "oled",
        "source": "精选纯黑",
        "label": "深邃纯黑",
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
    rel_path = local_path.replace(os.sep, "/")
    return f"{SITE_BASE_URL}/{rel_path}"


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


def build_category_items(
    cat_config: dict,
    week_id: str,
    week_label: str,
    existing_urls: set[str],
) -> list[dict]:
    limit = cat_config["limit"]
    items = []
    idx = 0

    while len(items) < limit and idx < limit * 5:
        seed_raw = f"{week_id}-{cat_config['category']}-{idx}"
        short_hash = hashlib.md5(seed_raw.encode("utf-8")).hexdigest()[:10]
        photo_id = f"{cat_config['category']}-{short_hash}"
        encoded_seed = urllib.parse.quote(short_hash)

        img_url = f"https://picsum.photos/seed/{encoded_seed}/1170/2532"

        try:
            final_image = maybe_cache_image(photo_id, img_url, week_id)
        except Exception as e:
            print(f"[Cache] 缓存 {photo_id} 失败，回退直链: {e}")
            final_image = img_url

        idx += 1
        if final_image in existing_urls:
            continue
        existing_urls.add(final_image)

        items.append({
            "id": photo_id,
            "title": f"{cat_config['label']} #{len(items) + 1}",
            "category": cat_config["category"],
            "source": cat_config["source"],
            "photographer": "Picsum 精选",
            "image": final_image,
            "week_id": week_id,
            "week_label": week_label,
        })

    print(f"分类 [{cat_config['category']}] 生成 {len(items)} 张")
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

    cleaned_existing = []
    existing_urls = set()
    for item in existing_items:
        img = item.get("image", "").strip()
        if not img or "loremflickr.com" in img:
            continue
        # 若历史条目为相对路径，自动补全为绝对 URL
        if img.startswith("./"):
            img = f"{SITE_BASE_URL}/{img[2:]}"
        elif img.startswith("/"):
            img = f"{SITE_BASE_URL}{img}"
        item["image"] = img
        item.setdefault("week_id", week_id)
        item.setdefault("week_label", week_label)
        if img not in existing_urls:
            existing_urls.add(img)
            cleaned_existing.append(item)

    new_wallpapers = []
    for cat in CATEGORIES:
        new_wallpapers.extend(
            build_category_items(cat, week_id, week_label, existing_urls)
        )

    combined = new_wallpapers + cleaned_existing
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
