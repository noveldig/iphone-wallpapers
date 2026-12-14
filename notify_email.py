import json
import os
import urllib.request

RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "").strip()
NOTIFY_EMAIL = os.environ.get("NOTIFY_EMAIL", "").strip()
SITE_URL = os.environ.get("SITE_URL", "").strip()
SENDER_EMAIL = os.environ.get(
    "SENDER_EMAIL", "Wallpaper Hub <onboarding@resend.dev>"
).strip()


def send_weekly_digest():
    if not RESEND_API_KEY or not NOTIFY_EMAIL:
        print("缺少 RESEND_API_KEY 或 NOTIFY_EMAIL，已跳过 Resend 邮件通知。")
        return

    if not os.path.exists("wallpapers.json"):
        print("未找到 wallpapers.json，已跳过邮件通知。")
        return

    with open("wallpapers.json", "r", encoding="utf-8") as f:
        wallpapers = json.load(f)

    if not wallpapers:
        print("wallpapers.json 为空，已跳过邮件通知。")
        return

    latest_week = wallpapers[0].get("week_id")
    current_week_items = [
        w for w in wallpapers if w.get("week_id") == latest_week
    ] or wallpapers
    week_title = (
        current_week_items[0].get("week_label", "本周")
        if current_week_items
        else "本周"
    )

    seen_cats = set()
    featured = []
    for item in current_week_items:
        cat = item.get("category")
        if cat not in seen_cats:
            seen_cats.add(cat)
            featured.append(item)
        if len(featured) >= 3:
            break

    cards_html = "".join(
        f"""
        <td style="width:33.3%; padding:6px; vertical-align:top;">
          <a href="{SITE_URL or item['image']}" style="text-decoration:none; color:#1d1d1f; display:block;">
            <img src="{item['image']}" alt="{item['title']}" style="width:100%; border-radius:14px; display:block; aspect-ratio:1170/2532; object-fit:cover;" />
            <div style="font-size:12px; font-weight:500; margin-top:8px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{item['title']}</div>
            <div style="font-size:11px; color:#86868b;">{item['source']}</div>
          </a>
        </td>
        """
        for item in featured
    )

    cta_html = (
        f'<a href="{SITE_URL}" style="display:inline-block; background:#1d1d1f; color:#ffffff; text-decoration:none; font-size:14px; font-weight:500; padding:12px 28px; border-radius:999px; margin-top:24px;">打开 iPhone 13 Pro 墙纸馆</a>'
        if SITE_URL
        else ""
    )

    html_body = f"""
    <div style="background:#fbfbfd; padding:40px 16px; font-family:-apple-system,BlinkMacSystemFont,'SF Pro Display','PingFang SC',sans-serif; color:#1d1d1f;">
      <div style="max-width:560px; margin:0 auto; background:#ffffff; border-radius:24px; padding:32px 24px; border:1px solid rgba(0,0,0,0.06); text-align:center;">
        <h2 style="margin:0 0 6px; font-size:22px; font-weight:600; letter-spacing:-0.02em;">{week_title}精选壁纸已更新</h2>
        <p style="margin:0 0 24px; font-size:13px; color:#86868b;">本周新增 {len(current_week_items)} 张 1170 × 2532 点对点高清竖屏壁纸</p>
        <table style="width:100%; border-collapse:collapse; table-layout:fixed;">
          <tr>{cards_html}</tr>
        </table>
        {cta_html}
      </div>
    </div>
    """

    payload = json.dumps({
        "from": SENDER_EMAIL,
        "to": [NOTIFY_EMAIL],
        "subject": f"{week_title} iPhone 13 Pro 精选壁纸已更新（新增 {len(current_week_items)} 张）",
        "html": html_body,
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=payload,
        headers={
            "Authorization": f"Bearer {RESEND_API_KEY}",
            "Content-Type": "application/json",
            "User-Agent": "WallpaperHub/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            print("Resend 邮件发送成功:", resp.read().decode("utf-8"))
    except Exception as e:
        print(f"Resend 邮件发送失败（已忽略不影响主流程）: {e}")


if __name__ == "__main__":
    send_weekly_digest()
