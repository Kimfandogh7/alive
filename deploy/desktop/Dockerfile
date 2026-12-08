# دسکتاپ سبک برای ایجنت ناظر — که مالک بتواند از راه مرورگر ببیند و خودش لاگین کند.
# ⚠️ این تصویر برای «دیدن صفحه و کار دستی» است، نه برای رد کردن کپچا.
FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      xvfb x11vnc novnc websockify \
      firefox-esr \
      fonts-dejavu fonts-noto-color-emoji \
      python3 python3-pip curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# صفحهٔ مجازی
ENV DISPLAY=:99
ENV RESOLUTION=1440x900x24

COPY start.sh /start.sh
RUN chmod +x /start.sh
EXPOSE 6080
CMD ["/start.sh"]
