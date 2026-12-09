#!/usr/bin/env bash
# ساخت ریپوی خصوصی روی GitHub و push کردن.
# توکن را در .env بگذار (هرگز در چت):
#     GH_TOKEN=ghp_xxx
#
# استفاده:
#     ./publish.sh                 → ریپو با نام sorush
#     ./publish.sh my-name "توضیح"
set -euo pipefail
cd "$(dirname "$0")"

if [ -f .env ]; then set -a; . ./.env; set +a; fi
: "${GH_TOKEN:?GH_TOKEN در .env ست نشده است}"

NAME="${1:-sorush}"
DESC="${2:-سروش — ایجنت پایدار روی تلگرام (حلقهٔ مرحلهٔ ۵)}"

echo "→ ساخت ریپوی خصوصی $NAME ..."
RESP=$(curl -s -X POST https://api.github.com/user/repos \
  -H "Authorization: Bearer $GH_TOKEN" \
  -H "Accept: application/vnd.github+json" \
  -d "{\"name\":\"$NAME\",\"private\":true,\"description\":\"$DESC\",\"auto_init\":false}")

OWNER=$(printf '%s' "$RESP" | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('owner',{}).get('login',''))" 2>/dev/null || true)
if [ -z "$OWNER" ]; then
  OWNER=$(curl -s -H "Authorization: Bearer $GH_TOKEN" https://api.github.com/user \
    | python3 -c "import sys,json;print(json.load(sys.stdin).get('login',''))")
  echo "  (ریپو از قبل بود یا ساخته شد — ادامه می‌دهیم)"
else
  echo "  ✅ ساخته شد: https://github.com/$OWNER/$NAME"
fi

git init -q 2>/dev/null || true
git add -A
git -c user.email="sorush@local" -c user.name="Sorush" commit -q -m "سروش: ایجنت پایدار روی تلگرام — کد، هویت، مستندات و نقشهٔ راه" || \
  echo "  (چیزی برای کامیت نبود)"

git branch -M main 2>/dev/null || true
git remote remove origin 2>/dev/null || true
git remote add origin "https://github.com/$OWNER/$NAME.git"
git push -u "https://x-access-token:$GH_TOKEN@github.com/$OWNER/$NAME.git" main:main
git branch --set-upstream-to=origin/main main 2>/dev/null || true

echo "✅ تمام: https://github.com/$OWNER/$NAME (خصوصی)"
echo "   یادآوری: توکن را از تنظیمات گیت‌هاب revoke/rotate کن."
