"""Single-worker Harf demo. All AI and remote OCR routes are private when enabled."""

import base64
import os
import secrets
import sys
import time
from collections import deque
from pathlib import Path

import uvicorn
from starlette.responses import PlainTextResponse
from starlette.staticfiles import StaticFiles

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "backend"))
os.environ.setdefault("APP_ENV", "production")
os.environ.setdefault("OMP_THREAD_LIMIT", "1")
os.environ.setdefault("OCR_MAX_FILE_BYTES", "5242880")
os.environ.setdefault("OCR_MAX_DIMENSION", "2500")
os.environ.setdefault("HYBRID_STRATEGY", "model_first_a3")
for model in Path("/usr/share/tesseract-ocr").glob("*/tessdata/urd.traineddata"):
    os.environ.setdefault("TESSDATA_DIR", str(model.parent))
    break

from app.config import get_settings  # noqa: E402
from app.main import app as api  # noqa: E402

settings = get_settings()
password = os.getenv("HARF_DEMO_PASSWORD", "")
if (settings.allow_live_inference or settings.allow_document_ocr) and not password:
    raise RuntimeError("Set HARF_DEMO_PASSWORD before enabling paid providers.")
if password and len(password) < 16:
    raise RuntimeError("Use a random demo password of at least 16 characters.")
expected = b"Basic " + base64.b64encode(("harf:" + password).encode())
api.mount("/", StaticFiles(directory=root / "frontend" / "dist", html=True))
recent = deque()
active = 0


async def app(scope, receive, send):
    global active
    if scope["type"] != "http":
        return await api(scope, receive, send)

    async def reply(code, message, headers=None):
        await PlainTextResponse(message, status_code=code, headers=headers)(scope, receive, send)

    if scope["path"] == "/ready" and scope["method"] == "GET":
        return await reply(200, "ready")
    headers = dict(scope["headers"])
    if password and not secrets.compare_digest(headers.get(b"authorization", b""), expected):
        return await reply(401, "Private demo", {"WWW-Authenticate": 'Basic realm="Harf"'})
    if scope["method"] != "POST":
        return await api(scope, receive, send)
    if headers.get(b"sec-fetch-site") == b"cross-site":
        return await reply(403, "Use the Harf page to submit.")
    length = headers.get(b"content-length", b"")
    if not length.isdigit() or len(length) > 10:
        return await reply(411, "Content length required")
    limit = settings.ocr_max_file_bytes + 65536 if scope["path"] == "/api/ocr/extract" else 131072
    if int(length) > limit:
        return await reply(413, "Request too large")
    now = time.monotonic()
    while recent and recent[0] < now - 60:
        recent.popleft()
    if len(recent) >= 12 or active >= 2:
        return await reply(429, "Demo busy. Try again shortly.", {"Retry-After": "15"})
    recent.append(now)
    active += 1
    try:
        await api(scope, receive, send)
    finally:
        active -= 1


if __name__ == "__main__":
    uvicorn.run(
        app,
        host=os.getenv("HARF_BIND_HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        access_log=False,
    )
