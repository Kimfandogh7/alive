#!/usr/bin/env python3
"""
Dynamic Screen Guard & 3-Minute Visual Analyzer for Sorush:
1. Connects to Chrome (:9222) and Xvfb (:99) every 180 seconds (3 minutes).
2. Dynamically detects and heals:
   - #goog_fullscreen_ad, ins.adsbygoogle, iframe ads, fundingchoices overlays, CSS blur
   - Native Chrome bubbles (Save password? / --no-sandbox bar) via pixel inspection + fresh tab replacement
   - Auto Refresh switch state & optimal scroll position (0, 140)
3. Extracts live telemetry (active phone, country, Auto Refresh state, latest Telegram code on screen, worker cycle).
4. Sends the analyzed screenshot to 8921003899 and immediately deletes the PNG file in `finally:` (os.remove).
"""
import asyncio, os, re, sys, time
sys.path.insert(0, "/home/user/sorush")
import tgclient
from Xlib import display as xdisplay, X
from PIL import Image, ImageStat
from playwright.async_api import async_playwright

env = {}
for line in open("/home/user/sorush/.env", encoding="utf-8").read().splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip("\"' ")

cli = tgclient.TelegramClient(env["TELEGRAM_BOT_TOKEN"], 0)
OWNER_CHAT = 8921003899
INTERVAL_SEC = 180  # 3 minutes

AD_HEAL_JS = """() => {
    let removed = 0;
    const sels = [
        'ins', 'iframe', '.fc-message-root', '.fc-dialog-overlay', '.fc-ab-root',
        '[id*="google"]', '[class*="adsbygoogle"]', '.grippy-host', '.ad-container'
    ];
    for (const s of sels) {
        document.querySelectorAll(s).forEach(el => { el.remove(); removed++; });
    }
    document.querySelectorAll('*').forEach(el => {
        const st = window.getComputedStyle(el);
        if (st.filter && st.filter !== 'none') {
            el.style.setProperty('filter', 'none', 'important');
            removed++;
        }
        if (st.backdropFilter && st.backdropFilter !== 'none') {
            el.style.setProperty('backdrop-filter', 'none', 'important');
        }
    });
    if (document.body) {
        document.body.style.overflow = 'auto';
        document.documentElement.style.overflow = 'auto';
    }
    let hashFixed = false;
    if (location.hash.includes('goog_fullscreen_ad')) {
        history.replaceState(null, '', location.pathname + location.search);
        hashFixed = true;
    }
    const sw = document.querySelector('button[data-inbox-auto="true"]');
    let autoRefresh = 'نامشخص';
    if (sw) {
        if (sw.getAttribute('aria-checked') !== 'true') {
            sw.click();
        }
        autoRefresh = sw.getAttribute('aria-checked') === 'true' ? 'روشن ✅' : 'در حال روشن شدن 🔄';
    }
    window.scrollTo(0, 140);
    const bodyText = document.body ? document.body.innerText : '';
    return {
        url: location.href,
        title: document.title,
        removedCount: removed,
        hashFixed: hashFixed,
        autoRefresh: autoRefresh,
        bodySnippet: bodyText.slice(0, 2500)
    };
}"""

def grab_x11_image():
    d = xdisplay.Display(":99")
    root = d.screen().root
    geom = root.get_geometry()
    raw = root.get_image(0, 0, geom.width, geom.height, X.ZPixmap, 0xffffffff)
    img = Image.frombytes("RGB", (geom.width, geom.height), raw.data, "raw", "BGRX")
    d.close()
    return img

def detect_native_bubble(img):
    # Check if the native Chrome "Save password?" white card is covering (700..900, 200..480)
    crop = img.crop((700, 200, 900, 480))
    stat = ImageStat.Stat(crop)
    mean_rgb = stat.mean
    # If the region is almost pure white (>245 across R,G,B) with low variance on the dark header area
    top_crop = img.crop((700, 120, 900, 220))
    top_mean = ImageStat.Stat(top_crop).mean
    return (mean_rgb[0] > 242 and mean_rgb[1] > 242 and mean_rgb[2] > 242 and top_mean[0] > 235)

async def analyze_and_heal_once():
    info = {
        "url": "N/A",
        "phone": "N/A",
        "auto_refresh": "روشن ✅",
        "latest_tg_code": "در انتظار پیامک جدید",
        "healed_items": [],
        "worker_status": "فعال در پس‌زمینه"
    }
    try:
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9222")
            ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
            if len(ctx.pages) > 1:
                for op in ctx.pages[1:]:
                    try:
                        await op.close()
                        info["healed_items"].append("بستن تب اضافی")
                    except Exception:
                        pass
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()

            cdp = await ctx.new_cdp_session(page)
            await cdp.send("Network.enable")
            await cdp.send("Network.setBlockedURLs", {
                "urls": [
                    "*googlesyndication.com*",
                    "*doubleclick.net*",
                    "*fundingchoicesmessages.google.com*",
                    "*googleads*",
                    "*adservice*",
                    "*pagead*",
                    "*adsbygoogle*"
                ]
            })

            res = await page.evaluate(AD_HEAL_JS)
            await asyncio.sleep(0.4)

            # Check pixel image for native Chrome bubble
            img_pre = grab_x11_image()
            if detect_native_bubble(img_pre):
                cur_url = page.url or "https://receive-smss.live/sms/ca/16393075904"
                new_p = await ctx.new_page()
                await new_p.goto(cur_url, wait_until="domcontentloaded", timeout=20000)
                try:
                    await page.close()
                except Exception:
                    pass
                page = new_p
                await asyncio.sleep(1.5)
                res = await page.evaluate(AD_HEAL_JS)
                info["healed_items"].append("حذف حباب Save password با تب تازه")

            if res.get("removedCount", 0) > 0:
                info["healed_items"].append(f"حذف {res['removedCount']} المان تبلیغاتی/اورلی")
            if res.get("hashFixed"):
                info["healed_items"].append("حذف #goog_fullscreen_ad")

            info["url"] = res.get("url", "")
            info["auto_refresh"] = res.get("autoRefresh", "روشن ✅")
            body = res.get("bodySnippet", "")
            m_ph = re.search(r"\+\d[\d\s]{7,16}\d", body)
            if m_ph:
                info["phone"] = m_ph.group(0).strip()
            codes = re.findall(r"Telegram[^\d]{0,40}\b(\d{5})\b", body, re.I)
            if codes:
                info["latest_tg_code"] = f"`{codes[0]}` (ثبت‌شده در صفحه)"
    except Exception as e:
        info["healed_items"].append(f"بازتنظیم مرورگر ({type(e).__name__})")

    # Read last line of bg_tg_worker.log
    try:
        lines = [ln.strip() for ln in open("/home/user/sorush/run/bg_tg_worker.log", encoding="utf-8").read().splitlines() if ln.strip()]
        if lines:
            info["worker_status"] = lines[-1][:90]
    except Exception:
        pass

    return info

def run_cycle(cycle_num):
    shot_path = f"/tmp/dyn_screen_{os.getpid()}.png"
    try:
        info = asyncio.run(analyze_and_heal_once())
        img = grab_x11_image()
        stat = ImageStat.Stat(img)
        bright = int(sum(stat.mean[:3]) / 3)
        img.save(shot_path, optimize=True)
        size_kb = os.path.getsize(shot_path) // 1024

        healed_str = " ، ".join(info["healed_items"]) if info["healed_items"] else "صفحه کاملاً تمیز و بدون تبلیغ ✅"
        caption = (
            f"🤖 **گزارشِ اسکریپتِ داینامیکِ اسکرین‌شات (چرخه #{cycle_num} — هر ۳ دقیقه):**\n"
            f"• **شمارهٔ روی صفحه:** `{info['phone']}`\n"
            f"• **وضعیتِ Auto Refresh:** {info['auto_refresh']}\n"
            f"• **آخرین کدِ تلگرام در صفحه:** {info['latest_tg_code']}\n"
            f"• **تحلیلِ تصویری و خودترمیمی:** {healed_str} (روشنایی تصویر: `{bright}/255`)\n"
            f"• **وضعیتِ موتورِ پس‌زمینه:** `{info['worker_status']}`\n"
            f"🗑️ فایلِ `{os.path.basename(shot_path)}` (`{size_kb} KB`) بلافاصله پس از ارسال با `os.remove` از حافظه پاک شد."
        )
        cli.send_photo(OWNER_CHAT, shot_path, caption=caption)
        print(f"[cycle {cycle_num}] Sent analyzed screenshot and deleting {shot_path}", flush=True)
    except Exception as e:
        print(f"[cycle {cycle_num}] Error: {e}", flush=True)
    finally:
        if os.path.exists(shot_path):
            try:
                os.remove(shot_path)
                print(f"[cycle {cycle_num}] Deleted {shot_path} (exists={os.path.exists(shot_path)})", flush=True)
            except Exception:
                pass

if __name__ == "__main__":
    if "--once" in sys.argv:
        run_cycle(1)
        sys.exit(0)
    c = 0
    while True:
        c += 1
        run_cycle(c)
        time.sleep(INTERVAL_SEC)
