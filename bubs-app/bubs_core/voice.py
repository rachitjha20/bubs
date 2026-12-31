"""Voice input (2.0.0b30): speech to text for the message box, in Bubs Desktop and the web app.

Two ways, chosen with the `voice` setting:
- "local" (the default and the one Bubs recommends): whisper.cpp on this computer, through the optional
  pywhispercpp package (`pip install bubs-app[voice]`; Bubs Desktop ships it). The speech model (about
  80 MB, multilingual) is downloaded once, from Hugging Face, when the person first asks for it, and
  checked against its SHA-256. Audio never leaves the computer, and it costs nothing.
- "provider": the person's own AI key, OpenAI (gpt-4o-mini-transcribe) or Gemini. The audio goes to that
  provider and costs a little per minute.

Clients send 16 kHz, 16-bit mono WAV, at most MAX_SECONDS long. Audio is never kept: a temporary file holds
it while the model reads it and is removed straight after.
"""
import base64
import hashlib
import io
import json
import os
import tempfile
import threading
import urllib.request
import uuid
import wave

from . import BubsError, __version__, keys
from .db import home

MODEL = {"name": "ggml-base-q8_0.bin", "size": 81768585,
         "sha256": "c577b9a86e7e048a0b7eada054f4dd79a56bbfa911fbdacf900ac5b567cbb7d9",
         "url": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base-q8_0.bin"}
MAX_SECONDS = 300
RATE = 16000
OPENAI_MODEL = "gpt-4o-mini-transcribe"
GEMINI_MODEL = "gemini-3.8-flash"

_lock = threading.Lock()
_state = {"downloading": False, "done": 0, "error": None}
_model = {"path": None, "obj": None}


def models_dir():
    return os.path.join(home(), "models")


def model_path():
    return os.path.join(models_dir(), MODEL["name"])


def local_available():
    try:
        import pywhispercpp.model  # noqa: F401
        return True
    except Exception:
        return False


def status(cfg):
    """What the voice button needs to know. Never a key."""
    with _lock:
        dl = dict(_state)
    prov = cfg.get("voice_provider") or "openai"
    return {
        "mode": cfg.get("voice") or "local",
        "local": {"available": local_available(), "model_ready": os.path.isfile(model_path()),
                  "model_mb": round(MODEL["size"] / 1e6), "downloading": dl["downloading"],
                  "progress": round(dl["done"] / MODEL["size"], 3) if dl["downloading"] else None, "error": dl["error"]},
        "provider": {"name": prov, "key": keys.where(prov) != "missing"},
    }


def download(opener=None):
    """Start fetching the speech model in the background, once. Returns at once."""
    with _lock:
        if _state["downloading"] or os.path.isfile(model_path()):
            return
        _state.update(downloading=True, done=0, error=None)

    def work():
        os.makedirs(models_dir(), exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".speech-", suffix=".part", dir=models_dir())
        h = hashlib.sha256()
        try:
            req = urllib.request.Request(MODEL["url"], headers={"user-agent": "bubs-app"})
            with (opener or urllib.request.urlopen)(req, timeout=60) as r, os.fdopen(fd, "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
                    h.update(chunk)
                    with _lock:
                        _state["done"] += len(chunk)
                        if _state["done"] > MODEL["size"] * 1.05:
                            raise BubsError("the speech model is bigger than expected; not used")
            if h.hexdigest() != MODEL["sha256"]:
                raise BubsError("the speech model didn't match its checksum; not used. Try again.")
            os.replace(tmp, model_path())
            with _lock:
                _state.update(downloading=False, error=None)
        except Exception as e:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            with _lock:
                _state.update(downloading=False, error=str(e) if isinstance(e, BubsError) else
                              f"couldn't download the speech model ({type(e).__name__}). Check the internet connection.")
    threading.Thread(target=work, daemon=True).start()


def check_wav(raw):
    """Base64 WAV from a client: 16 kHz, 16-bit, mono or stereo, not too long. Returns the bytes."""
    if not isinstance(raw, str) or not raw:
        raise BubsError("no audio was sent")
    if len(raw) > (MAX_SECONDS * RATE * 2 * 2) * 4 // 3 + 1024:
        raise BubsError(f"that recording is too long; keep it under {MAX_SECONDS // 60} minutes")
    try:
        data = base64.b64decode(raw, validate=True)
        with wave.open(io.BytesIO(data)) as w:
            ok = w.getframerate() == RATE and w.getsampwidth() == 2 and w.getnchannels() in (1, 2)
            secs = w.getnframes() / RATE
    except Exception:
        raise BubsError("the audio isn't a WAV file Bubs can read") from None
    if not ok:
        raise BubsError("the audio must be 16 kHz, 16-bit WAV")
    if secs > MAX_SECONDS:
        raise BubsError(f"that recording is too long; keep it under {MAX_SECONDS // 60} minutes")
    if secs < 0.2:
        raise BubsError("that was too short to hear anything")
    return data


def transcribe(cfg, raw, mode=None, opener=None):
    data = check_wav(raw)
    mode = mode or cfg.get("voice") or "local"
    if mode == "local":
        return {"text": _local(data), "mode": "local"}
    if mode == "provider":
        prov = cfg.get("voice_provider") or "openai"
        return {"text": _openai(data, opener) if prov == "openai" else _gemini(data, opener), "mode": "provider"}
    raise BubsError('mode must be "local" or "provider"')


def _local(data):
    if not local_available():
        raise BubsError("speech on this computer needs the voice part of Bubs (pip install 'bubs-app[voice]'). "
                        "Or use your AI provider in Settings.")
    if not os.path.isfile(model_path()):
        raise BubsError("the speech model isn't downloaded yet")
    from pywhispercpp.model import Model
    with _lock:
        if _model["path"] != model_path():
            _model.update(obj=Model(model_path(), n_threads=max(1, min(8, (os.cpu_count() or 2) - 1)),
                                    print_progress=False, print_realtime=False, redirect_whispercpp_logs_to=None),
                          path=model_path())
        m = _model["obj"]
    fd, tmp = tempfile.mkstemp(prefix="bubs-voice-", suffix=".wav")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        segs = m.transcribe(tmp, language="auto")
    finally:
        os.unlink(tmp)
    return " ".join(s.text.strip() for s in segs if s.text.strip()).strip()


def _key(name):
    k = keys.get(name, os.environ)
    if not k:
        raise BubsError(f"voice through {name} needs a {name} key: add it in Settings, or use speech on this computer")
    return k


def _send(req, opener):
    try:
        with (opener or urllib.request.urlopen)(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise BubsError(f"the provider couldn't turn that into text (error {e.code})") from None
    except OSError:
        raise BubsError("couldn't reach the provider for speech to text") from None


def _openai(data, opener=None):
    key, b = _key("openai"), uuid.uuid4().hex
    base = (os.environ.get("BUBS_OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n{OPENAI_MODEL}\r\n"
            f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"speech.wav\"\r\n"
            "Content-Type: audio/wav\r\n\r\n").encode() + data + f"\r\n--{b}--\r\n".encode()
    req = urllib.request.Request(base + "/audio/transcriptions", data=body, method="POST",
                                 headers={"authorization": f"Bearer {key}", "content-type": f"multipart/form-data; boundary={b}",
                                          "user-agent": f"bubs-app/{__version__}"})
    return str(_send(req, opener).get("text") or "").strip()


def _gemini(data, opener=None):
    key = _key("gemini")
    base = (os.environ.get("BUBS_GEMINI_BASE_URL") or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
    body = {"contents": [{"parts": [{"text": "Write down exactly what is said in this recording, in its own language. "
                                             "Reply with only the words said."},
                                    {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(data).decode()}}]}]}
    req = urllib.request.Request(f"{base}/models/{GEMINI_MODEL}:generateContent", data=json.dumps(body).encode(),
                                 method="POST", headers={"x-goog-api-key": key, "content-type": "application/json",
                                                                    "user-agent": f"bubs-app/{__version__}"})
    out = _send(req, opener)
    parts = ((out.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    return " ".join(p.get("text", "") for p in parts).strip()
