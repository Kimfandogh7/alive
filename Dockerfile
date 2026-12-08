FROM python:3.12-slim

# هیچ وابستگی بیرونی لازم نیست — فقط کتابخانهٔ استاندارد.
WORKDIR /app
COPY . .

ENV PYTHONUNBUFFERED=1 \
    SOURCE=telegram \
    WORKDIR=/app/run \
    PYTHONDONTWRITEBYTECODE=1

# پوشهٔ وضعیت ماندگار باشد تا offset از دست نرود
VOLUME ["/app/run"]

CMD ["bash", "supervise.sh"]
