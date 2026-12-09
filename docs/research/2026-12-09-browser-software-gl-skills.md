# بهینه‌سازی گرافیکی مرورگر بدون GPU و اسکیل‌های سبک ایجنت در گیت‌هاب (پاسخ به ۶۶۳)

> گردآوری‌شده توسط پاسبان — بر پایهٔ اندازه‌گیری‌های واقعی همین کانتینر + پروژه‌های گیت‌هاب (۲۰۲۵–۲۰۲۶).

---

## ۱) واقعیتِ سخت‌افزاریِ اندازه‌گیری‌شده در همین سندباکس
- **CPU:** ۲ هسته (`nproc = 2`) · **RAM:** `1.9 GiB` (`Swap: 0B`) · **`/dev/shm`:** `992M` · **GPU:** ندارد (`ls: cannot access '/dev/dri': No such file or directory`).
- **نکتهٔ مهم دربارهٔ RAM زیاد (مثلاً ۲۸ گیگ):** رم بالا مانع کرش OOM و `/dev/shm` می‌شود، **اما خودش سرعت رندر گرافیکی را بالا نمی‌برد**؛ در نبود GPU، کل بار رندر روی **CPU (رستر نرم‌افزاری)** می‌افتد. پس کلید سرعت، تعویض موتور رستر به Mesa `llvmpipe` و کم‌کردن کارِ compositor و DOM است.

---

## ۲) چرا مرورگر در Xvfb کند و `Page Unresponsive` می‌شود؟ (SwiftShader در برابر Mesa `llvmpipe`)

| معیار | SwiftShader (پیش‌فرض فعلی در ابزارها) | Mesa `llvmpipe` (رستر چندنخی LLVM روی CPU) | منبع |
|---|---|---|---|
| **مصرف CPU در Xvfb** | ~۹۹۹٪ (مبنا) | **~۵۱۳٪ (حدود ۴۹٪ کمتر)** | [`botswin/BotBrowser`](https://github.com/botswin/BotBrowser/blob/main/docs/guides/deployment/LINUX_GPU_BACKEND.md) |
| **زمان فریم و تست** | ۴۰۰–۶۰۰ms در هر فریم | **۲۰۰–۲۳۰ms (۲٫۴× تا ۴× سریع‌تر)** | [`andyfangdz/airplane-systems#77`](https://github.com/andyfangdz/airplane-systems/pull/77) |
| **پشتیبانی WebGL1 / WebGL2** | deprecated / پشت `--enable-unsafe-swiftshader` | بومی و پایدار با `libegl1` + `libegl-mesa0` + `libgl1-mesa-dri` | [`Oni-giri/browser-pier#215`](https://github.com/Oni-giri/browser-pier/issues/215) |

### فلگ‌های پیشنهادی برای تست روی Xvfb بدون GPU
1. اگر پکیج‌های Mesa نصب باشند (`libegl1`, `libegl-mesa0`, `libgl1-mesa-dri`):
   - **بگذارید:** `--use-gl=angle --use-angle=gl-egl --ignore-gpu-blocklist` (یا `--use-angle=gl` در کروم جدید)
   - **برای صفحات عادی مثل React/Arena:** `--disable-gpu-compositing` (رستر صفحات ۲بعدی را از مسیر GL خارج می‌کند تا اسکرول/تایپ روی CPU سنگین نشود — [`Oni-giri/browser-pier#215`](https://github.com/Oni-giri/browser-pier/issues/215))
   - **حذف کنید:** `--disable-gpu` و `--enable-unsafe-swiftshader` و `--use-angle=swiftshader` (چون با `--use-angle=gl` تداخل دارند)
   - **کنترل حافظه و پیکسل:** `--disable-dev-shm-usage` (جلوگیری از کرش `/dev/shm` — [`rendershot`](https://dev.to/rendershot/headless-chromium-at-scale-four-fixes-for-a-fleet-that-kept-eating-ram-1mdp)) + `--force-device-scale-factor=1` (`DPR=1` به‌جای `DPR=2` که پیکسل‌ها را ۴ برابر می‌کند — [`lowcpu-browser-verify`](https://github.com/cnskycn/lowcpu-browser-verify))
   - **نکتهٔ `LP_NUM_THREADS`:** روی میزبان‌های چندمقیاسه می‌توان تعداد تردِ `llvmpipe` را با `LP_NUM_THREADS` تنظیم کرد تا کروم و X11/VNC سرِ هسته‌ها قفل نشوند.

---

## ۳) اسکیل‌ها و ابزارهای سبک مرورگر برای ایجنت در گیت‌هاب

1. **[`obra/superpowers-chrome`](https://github.com/obra/superpowers-chrome)** — اسکیل و MCP صفر-وابستگی روی **CDP** (`chrome-ws`):
   - بدون `npm install`؛ وب‌سوکت مستقیم، مدیریت خودکار دیالوگ‌های JS (`alert`/`confirm`/`beforeunload`) تا اتصال قفل نشود، و تزریق مستقیم فلگ‌ها با `CHROME_EXTRA_ARGS`.
2. **[`Nand-R/browserd`](https://github.com/Nand-R/browserd)** — کروم ماندگار روی Xvfb + noVNC برای ایجنت‌های کدنویس:
   - الگوی جداسازی دستورات ایجنت از نشست live-view مالک (`bx handoff`) تا کلیدهای ایجنت و مالک روی هم نیفتند؛ هر تب ایجنت در پنجرهٔ خودش تا کروم فقط تب روبرو را رندر کند.
3. **[`vercel-labs/agent-browser`](https://github.com/code-yeongyu/oh-my-openagent/issues/8667)** — اسکیل CLI سریع با `--cdp` و `--pin-tab` برای قفل‌شدن روی یک تب خاص.
4. **[`cnskycn/lowcpu-browser-verify`](https://github.com/cnskycn/lowcpu-browser-verify)** — محدودکردن `viewport` (`1000×700` با `DPR=1`) و مهار `requestAnimationFrame` برای کاهش شدید مصرف CPU در نبود GPU.

---

## ۴) اقدام فوری برای مشکلِ ارنا در دسکتاپِ سروش
1. **نظرسنجی بعد از هر پیام در Arena (نکتهٔ ۶۶۳):** پس از بسته‌شدن پیام، اگر مودال نظرسنجی باز شد، باید **«Keep working»** کلیک شود تا دکمهٔ ارسال دوباره فعال شود.
2. **حذف کندی تایپ روی DOM سنگین:** به‌جای تایپ حرف‌به‌حرف `xdotool`، از **CDP `Input.insertText`** یا پیست یک‌جا (`xclip` + `Ctrl+V`) استفاده شود تا React فقط یک بار رندر کند.
3. **تست پرچم‌های `llvmpipe` + `--disable-gpu-compositing` + `DPR=1`:** روی کانتینر دسکتاپ سروش ابتدا `nproc` و `free -h` و نصب `libegl-mesa0`/`libgl1-mesa-dri` بررسی و مقایسه شود.
