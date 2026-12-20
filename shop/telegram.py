"""The few Telegram Bot API calls the shop needs, using only Python itself."""
import json
import mimetypes
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


class ApiError(Exception):
    """Telegram answered, and the answer was no."""
    def __init__(self, code, text):
        super().__init__(f"{code}: {text}")
        self.code, self.text = code, text


class NetworkError(Exception):
    """No usable answer: the request may or may not have gone through."""


class Telegram:
    def __init__(self, token, base="https://api.telegram.org"):
        self._url = f"{base}/bot{token}/"

    def call(self, method, _timeout=30, _files=None, **params):
        params = {k: v for k, v in params.items() if v is not None}
        if _files:
            body, kind = self._multipart(params, _files)
        else:
            body, kind = json.dumps(params).encode(), "application/json"
        for attempt in range(4):
            request = urllib.request.Request(self._url + method, body, {"Content-Type": kind})
            try:
                with urllib.request.urlopen(request, timeout=_timeout) as answer:
                    data = json.load(answer)
            except urllib.error.HTTPError as e:
                try:
                    data = json.load(e)
                except (ValueError, OSError):
                    raise NetworkError(f"{method}: HTTP {e.code}") from None
            except (OSError, ValueError) as e:
                raise NetworkError(f"{method}: {type(e).__name__}") from None
            if data.get("ok"):
                return data["result"]
            code, wait = data.get("error_code", 0), data.get("parameters", {}).get("retry_after")
            if code == 429 and wait and wait <= 60 and attempt < 3:     # refused unprocessed, so it is safe to repeat
                time.sleep(wait)
                continue
            if code >= 500:
                raise NetworkError(f"{method}: {code}")
            raise ApiError(code, data.get("description", "unknown error"))

    @staticmethod
    def _multipart(params, files):
        edge, out = uuid.uuid4().hex, bytearray()
        for name, value in params.items():
            value = value if isinstance(value, str) else json.dumps(value)
            out += f'--{edge}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, path in files.items():
            path = Path(path)
            kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            out += f'--{edge}\r\nContent-Disposition: form-data; name="{name}"; filename="{path.name}"\r\nContent-Type: {kind}\r\n\r\n'.encode()
            out += path.read_bytes() + b"\r\n"
        out += f"--{edge}--\r\n".encode()
        return bytes(out), f"multipart/form-data; boundary={edge}"

    def download(self, file_id):
        path = self.call("getFile", file_id=file_id)["file_path"]
        try:
            with urllib.request.urlopen(self._url.replace("/bot", "/file/bot", 1) + path, timeout=60) as answer:
                return answer.read()
        except (OSError, ValueError) as e:
            raise NetworkError(f"download: {type(e).__name__}") from None


def get_api():
    from django.conf import settings
    return Telegram(settings.BOT_TOKEN, settings.TELEGRAM_API)
