"""Windows-user protected Studio settings. Never serialize the private record to HTTP."""
import ctypes
import json
import os
import tempfile
from pathlib import Path
from threading import Lock

import httpx
from . import ai_usage
from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from .checklist_provider import ENDPOINT

MODELS = {"gpt-6.2-sol": "GPT-6.2 Sol", "gpt-6.3-astra": "GPT-6.3 Astra", "gpt-6-luna": "GPT-6 Luna"}
DEFAULT = next(iter(MODELS))
router = APIRouter()
_lock = Lock()


class Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def protect(data, encrypt):
    buf = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.addressof(buf))
    dest = Blob()
    library = ctypes.windll.crypt32
    operation = library.CryptProtectData if encrypt else library.CryptUnprotectData
    # UI forbidden, current user scope (no LOCAL_MACHINE flag).
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(dest)):
        raise OSError("Windows protection failed")
    try:
        return ctypes.string_at(dest.data, dest.size)
    finally:
        ctypes.memset(dest.data, 0, dest.size)
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dest.data))


class StudioSettings:
    def __init__(self, path):
        self.path = path

    def routes(self):
        if self.path.is_file():
            try:
                data = json.loads(protect(self.path.read_bytes(), False))
                if "routes" in data:
                    return data["routes"]
            except (OSError, ValueError, TypeError, AttributeError):
                return {}
        checklist = os.getenv("AIJA_V2_CHECKLIST_MODEL") or ""
        return {"analysis": checklist, "field": os.getenv("AIJA_V2_DETAILS_MODEL") or checklist}

    def for_task(self, task):
        model = self.routes().get(task)
        if not model:
            return "", None
        if self.path.is_file():
            data = json.loads(protect(self.path.read_bytes(), False))
            if "routes" in data:
                return data["key"], model
        return os.getenv("OPENAI_API_KEY", ""), model

    def read(self):
        if self.path.is_file():
            try:
                data = json.loads(protect(self.path.read_bytes(), False))
                return data["key"], data["model"], "Windows"
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                raise HTTPException(503, "Cannot unlock settings. Check your Windows account.") from None
        key = os.getenv("OPENAI_API_KEY", "")
        model = os.getenv("AIJA_V2_STUDIO_MODEL") or os.getenv("AIJA_V2_CHECKLIST_MODEL")
        return key, model, "Environment" if key else "None"

    def active(self):
        try:
            key, model, _ = self.read()
            return key, model
        except HTTPException:
            return "", None

    def public(self):
        key, model, source = self.read()
        return dict(has_key=bool(key), source=source, model=model or DEFAULT, models=MODELS,
                    enabled=bool(key and model), routes=self.routes(), usage=ai_usage.summary(self))

    def save(self, key, model, routes=None):
        temp = None
        try:
            encrypted = protect(json.dumps(dict(key=key, model=model, routes=self.routes() if routes is None else routes)).encode(), True)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as out:
                temp = Path(out.name)
                out.write(encrypted)
            temp.replace(self.path)
        except (OSError, AttributeError):
            raise HTTPException(503, "Could not save protected settings on Windows.") from None
        finally:
            if temp:
                temp.unlink(missing_ok=True)


def probe(key, model):
    try:
        response = ai_usage.post("test", ENDPOINT, headers={"Authorization": "Bearer " + key},
            timeout=15, follow_redirects=False, json={
                "model": model, "store": False, "input": "Return ok as true.",
                "max_output_tokens": 512,
                "text": {"format": {"type": "json_schema", "name": "probe", "strict": True,
                    "schema": {"type": "object", "properties": {"ok": {"type": "boolean"}},
                               "required": ["ok"], "additionalProperties": False}}}})
        if response.status_code >= 400:
            raise HTTPException(400, {
                401: "Key rejected. Check your OpenAI API key.",
                403: "Access denied. Check project permissions.",
                404: "Model unavailable. Choose another model.",
                429: "Check your API quota or retry later.",
            }.get(response.status_code, "OpenAI could not complete the test. Try another model or retry later."))
        data = response.json()
        if data["status"] == "completed" and any(
            json.loads(p["text"]).get("ok") is True for item in data["output"]
            for p in item.get("content", []) if p.get("type") == "output_text"
        ):
            return {"ok": True}
    except ai_usage.BudgetError as error:
        raise HTTPException(409, str(error)) from None
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        pass
    raise HTTPException(502, "Connection test failed. Check your connection and try again.")


def local(request):
    host = request.headers.get("host", "")
    if host not in ("127.0.0.1:8765", "localhost:8765") or request.headers.get("origin") not in (
        None, "http://" + host, "http://localhost:5173", "http://127.0.0.1:5173"
    ) or request.headers.get("x-studio-settings") != "1":
        raise HTTPException(403, "Use the local settings page.")
    return request.app.state.studio_settings


@router.get("/api/ai-settings")
def status(request: Request):
    return local(request).public()


@router.post("/api/ai-settings/{action}")
async def update(action: str, request: Request):
    store = local(request)
    if action not in {"save", "test", "remove", "budget"}:
        raise HTTPException(404)
    try:
        body = await request.json()
        if not isinstance(body, dict) or set(body) - {"key", "model", "routes", "cents"}:
            raise ValueError
        if action == "budget":
            cents = body.get("cents")
            if type(cents) is not int or not 0 <= cents <= 100000:
                raise ValueError
            ai_usage.set_limit(store, cents)
            return store.public()
        routes = body.get("routes")
        if routes is not None and (not isinstance(routes, dict) or set(routes) not in ({"field","analysis"},{"field","analysis","research"}) or
                                   any(v != "" and v not in MODELS for v in routes.values())):
            raise ValueError
        model = body.get("model")
        key = body.get("key", "")
        if action != "remove" and (model not in MODELS or not isinstance(key, str) or
            (key and (not key.isascii() or not key.isprintable() or " " in key or not 12 <= len(key) <= 512))):
            raise ValueError
    except (ValueError, TypeError):
        raise HTTPException(400, "Check the key and model.") from None
    with _lock:
        if action == "remove":
            try:
                store.path.unlink(missing_ok=True)
            except OSError:
                raise HTTPException(503, "Could not remove saved settings.") from None
            return store.public()
        key = key or store.read()[0]
        if not key:
            raise HTTPException(400, "Enter an API key.")
        if action == "save":
            store.save(key, model, routes)
            return store.public()
    result = await run_in_threadpool(probe, key, model)
    return {**result, "usage": ai_usage.summary(store)}
