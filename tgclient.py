"""کلاینت مینیمال تلگرام — فقط با کتابخانهٔ استاندارد (بدون pip)."""
import http.client
import json
import os
import shutil
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.telegram.org/bot{token}/{method}"
_IDEMPOTENT_METHODS = {
    "getUpdates",
    "setMessageReaction",
    "editMessageText",
    "deleteMessage",
    "getFile",
    "sendChatAction",
    "deleteWebhook",
    "getMe",
    "getChat",
    "getChatMember",
}


def _is_handshake_eof(err):
    cur = err
    for _ in range(4):
        if isinstance(cur, (ssl.SSLEOFError, ConnectionResetError)):
            return True
        cur = getattr(cur, "reason", None) or getattr(cur, "__cause__", None)
        if cur is None:
            break
    return False


class TelegramError(Exception):
    pass


class TelegramClient:
    def __init__(self, token, poll_timeout=50):
        self.token = token
        self.poll_timeout = poll_timeout

    def _call(self, method, params=None, read_timeout=None):
        url = API.format(token=self.token, method=method)
        data = urllib.parse.urlencode(params or {}).encode()
        attempts = 3 if method in _IDEMPOTENT_METHODS else (2 if method == "sendMessage" else 1)
        last_err = None
        payload = {}
        for attempt in range(attempts):
            req = urllib.request.Request(url, data=data, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=read_timeout or 30) as r:
                    payload = json.loads(r.read().decode() or "{}")
                last_err = None
                break
            except urllib.error.HTTPError as e:
                body = e.read().decode(errors="replace")
                if e.code == 409:
                    raise TelegramError("409: یک getUpdates یا webhook دیگر فعال است — deleteWebhook بزن")
                if e.code == 429:
                    retry_after = 1.5
                    try:
                        retry_after = float(json.loads(body).get("parameters", {}).get("retry_after", 1.5))
                    except Exception:
                        pass
                    if (method in _IDEMPOTENT_METHODS or method == "sendMessage") and attempt + 1 < attempts:
                        time.sleep(min(max(retry_after, 0.5) + 0.3, 10.0))
                        continue
                    raise TelegramError(f"429: rate limited (retry_after={retry_after}s)")
                raise TelegramError(f"HTTP {e.code}: {body[:200]}")
            except (ssl.SSLError, http.client.HTTPException, urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                last_err = e
                can_retry = (method in _IDEMPOTENT_METHODS) or (method == "sendMessage" and _is_handshake_eof(e))
                if can_retry and attempt + 1 < attempts:
                    time.sleep(0.5 * (3 ** attempt))
                    continue
                raise TelegramError(f"network: {e}")
            except Exception as e:
                raise TelegramError(f"network: {e}")
        if last_err is not None:
            raise TelegramError(f"network: {last_err}")
        if not payload.get("ok"):
            raise TelegramError(f"api: {str(payload)[:200]}")
        return payload.get("result")

    def get_updates(self, offset=0):
        """long polling — تلگرام خودش لحظه‌ای برمی‌گرداند، پس poll زودتر از موعد لازم نیست."""
        return self._call(
            "getUpdates",
            {"offset": offset, "timeout": self.poll_timeout, "allowed_updates": '["message"]'},
            read_timeout=self.poll_timeout + 20,
        )

    def send_message(self, chat_id, text, parse_mode=None):
        payload = {
            "chat_id": chat_id,
            "text": (text or "")[:4000],
            "disable_web_page_preview": "true",
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode
        return self._call("sendMessage", payload)

    def edit_message(self, chat_id, message_id, text, parse_mode=None):
        """ویرایش پیام خودمان — برای «یک پیام، همیشه تازه» در چنل.
        توجه: _call خودش result را برمی‌گرداند و در خطا استثنا می‌دهد."""
        payload = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": (text or "")[:4000],
            "disable_web_page_preview": "true",
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode
        return self._call("editMessageText", payload)

    def _multipart_call(self, method, boundary, body, timeout=90):
        url = API.format(token=self.token, method=method)
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
        for attempt in range(2):
            req = urllib.request.Request(url, data=body, method="POST", headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    payload = json.loads(r.read().decode())
                if not payload.get("ok"):
                    raise TelegramError(str(payload)[:200])
                return payload["result"]
            except urllib.error.HTTPError as e:
                raise TelegramError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:200]}")
            except (ssl.SSLError, http.client.HTTPException, urllib.error.URLError, ConnectionError, OSError) as e:
                if _is_handshake_eof(e) and attempt == 0:
                    time.sleep(0.8)
                    continue
                raise TelegramError(f"network: {e}")

    def send_document(self, chat_id, path, caption=""):
        """آپلود فایل مستندات (zip, md, json, ...) با ریتری روی خطای هندشیک TLS."""
        boundary = "----agentloop" + str(abs(hash(path + "doc")) % 10**9)
        parts = []
        for key, val in (("chat_id", str(chat_id)), ("caption", caption or "")):
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{val}\r\n".encode())
        data = open(path, "rb").read()
        name = path.rsplit("/", 1)[-1]
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{name}\"\r\n"
            f"Content-Type: application/octet-stream\r\n\r\n".encode() + data + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        return self._multipart_call("sendDocument", boundary, b"".join(parts), timeout=120)

    def send_photo(self, chat_id, path, caption=""):
        """آپلود multipart عکس — بدون کتابخانهٔ بیرونی."""
        boundary = "----agentloop" + str(abs(hash(path)) % 10**9)
        parts = []
        for key, val in (("chat_id", str(chat_id)), ("caption", caption or "")):
            parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{val}\r\n".encode()
            )
        data = open(path, "rb").read()
        name = path.rsplit("/", 1)[-1]
        ctype = "image/png" if name.lower().endswith(".png") else "image/jpeg"
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"{name}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n".encode() + data + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        return self._multipart_call("sendPhoto", boundary, b"".join(parts), timeout=60)

    def send_audio(self, chat_id, path, caption="", as_voice=False):
        """فرستادن فایل صوتی (mp3 به‌عنوان audio، ogg به‌عنوان voice)."""
        method = "sendVoice" if as_voice else "sendAudio"
        field = "voice" if as_voice else "audio"
        boundary = "----agentloop" + str(abs(hash(path + method)) % 10**9)
        parts = []
        for key, val in (("chat_id", str(chat_id)), ("caption", caption or "")):
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{val}\r\n".encode())
        data = open(path, "rb").read()
        name = path.rsplit("/", 1)[-1]
        ctype = "audio/ogg" if name.endswith(".ogg") else "audio/mpeg"
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{name}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n".encode() + data + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        req = urllib.request.Request(
            API.format(token=self.token, method=method),
            data=b"".join(parts), method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                payload = json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            raise TelegramError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:200]}")
        if not payload.get("ok"):
            raise TelegramError(str(payload)[:200])
        return payload["result"]

    def send_video(self, chat_id, path, caption=""):
        boundary = "----agentloop" + str(abs(hash(path + "video")) % 10**9)
        parts = []
        for key, val in (("chat_id", str(chat_id)), ("caption", caption or ""), ("supports_streaming", "true")):
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{val}\r\n".encode())
        data = open(path, "rb").read()
        name = path.rsplit("/", 1)[-1]
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"video\"; filename=\"{name}\"\r\n"
            f"Content-Type: video/mp4\r\n\r\n".encode() + data + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        req = urllib.request.Request(
            API.format(token=self.token, method="sendVideo"),
            data=b"".join(parts), method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                payload = json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            raise TelegramError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
        if not payload.get("ok"):
            raise TelegramError(str(payload)[:300])
        return payload["result"]

    def delete_message(self, chat_id, message_id):
        """حذف یک پیام (برای «پاک‌کردنِ کارت قبلی» طبق دستور مالک)."""
        return self._call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})

    def get_file(self, file_id):
        return self._call("getFile", {"file_id": file_id})

    def download(self, file_path, dest):
        url = f"https://api.telegram.org/file/bot{self.token}/{file_path}"
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".tmp"
        last_err = None
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=180) as r, open(tmp, "wb") as f:
                    shutil.copyfileobj(r, f)
                os.replace(tmp, dest)
                return os.path.getsize(dest)
            except (ssl.SSLError, http.client.HTTPException, urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                last_err = e
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                if attempt < 2:
                    time.sleep(0.5 * (3 ** attempt))
                    continue
                raise TelegramError(f"network: {e}")
        raise TelegramError(f"network: {last_err}")

    def set_message_reaction(self, chat_id, message_id, emoji="👀", big=False):
        """ریاکشن روی پیام — نشانهٔ «خواندم»."""
        return self._call("setMessageReaction", {
            "chat_id": chat_id,
            "message_id": message_id,
            "reaction": json.dumps([{"type": "emoji", "emoji": emoji}], ensure_ascii=False),
            "is_big": "true" if big else "false",
        })

    def typing(self, chat_id):
        """حس «زنده بودن» در سمت کاربر."""
        return self._call("sendChatAction", {"chat_id": chat_id, "action": "typing"})

    def delete_webhook(self):
        return self._call("deleteWebhook", {"drop_pending_updates": "false"})
