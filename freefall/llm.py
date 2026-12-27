"""Model clients: Ollama on this PC, or any OpenAI-compatible endpoint."""
from __future__ import annotations

import base64
import http.client
import json
import os
import queue
import socket
import threading
import urllib.request
from collections.abc import Iterator
from urllib.parse import urlparse

from .actions import SCHEMA
from .config import Config


class ModelError(RuntimeError):
    pass


class Cancelled(Exception):
    pass


def system_proxy(url) -> tuple[str, int] | None:
    """The Windows proxy setting, which VPN apps such as Hiddify use, for online requests only."""
    if url.scheme != "https" or urllib.request.proxy_bypass(url.hostname):
        return None
    address = urllib.request.getproxies().get("https", "")
    proxy = urlparse(address if "://" in address else f"http://{address}")
    return (proxy.hostname, proxy.port or 8080) if address and proxy.hostname else None


class Model:
    # Extras a provider refused, by (address, model), so that only the first request pays for finding out.
    _variant: dict[tuple, int] = {}

    def __init__(self, cfg: Config, key: str = ""):
        self._key = key or os.environ.get(cfg.model.api_key_env, "")
        self.cfg = cfg.model
        self.online = cfg.mode == "online"
        self._idle: http.client.HTTPConnection | None = None  # an open connection, ready for the next request
        self._lock = threading.Lock()

    def ask(self, system: str, user: str, image: bytes | None, cancel: threading.Event, schema: dict = SCHEMA) -> str:
        return "".join(self.stream(system, user, image, cancel, schema))

    def stream(self, system: str, user: str, image: bytes | None, cancel: threading.Event,
               schema: dict | None = SCHEMA) -> Iterator[str]:
        """The answer piece by piece, as the model writes it."""
        b64 = base64.b64encode(image).decode() if image else None
        if self.online:
            yield from self._stream_online(system, user, b64, cancel, schema)
            return
        message = {"role": "user", "content": user}
        if b64:
            message["images"] = [b64]
        for line in self._lines("/api/chat", self._local(system, message, schema, 600 if schema else 900), cancel):
            data = _json(line)
            if "error" in data:
                raise ModelError(str(data["error"]))
            yield (data.get("message") or {}).get("content") or ""

    def _local(self, system: str, message: dict, schema: dict, length: int) -> dict:
        return {
            "model": self.cfg.name, "stream": True, "keep_alive": "30m",
            **({"format": schema} if schema else {}),
            "think": False,  # hidden reasoning would cost minutes on a laptop processor
            "messages": [{"role": "system", "content": system}, message],
            "options": {"num_ctx": self.cfg.context, "temperature": 0, "num_predict": length},
        }

    def _stream_online(self, system, user, b64, cancel, schema) -> Iterator[str]:
        content = [{"type": "text", "text": user}]
        if b64:
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
        body = {"model": self.cfg.name, "stream": True,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}]}
        fast = {"reasoning_effort": "low"}  # long reasoning is the main delay with current models
        strict = {"response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}}}
        variants = [{**fast, **strict}, strict, fast, {}] if schema else [fast, {}]  # not every provider accepts both
        known = (self.cfg.base_url, self.cfg.name, bool(schema))
        for i in range(self._variant.get(known, 0), len(variants)):
            try:
                for line in self._lines("/chat/completions", body | variants[i], cancel):
                    if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
                        continue
                    data = _json(line[5:])
                    if "error" in data:
                        raise ModelError(str(data["error"])[:300])
                    for choice in data.get("choices") or []:
                        yield (choice.get("delta") or {}).get("content") or ""
                self._variant[known] = i
                return
            except ModelError as e:
                if "answered 400" not in str(e) or i == len(variants) - 1:
                    raise

    def warm_up(self, system: str = "") -> None:
        """Load the local model and let it read the instructions in advance: it remembers them between commands."""
        if not self.online:
            for _ in self._lines("/api/chat", self._local(system, {"role": "user", "content": "Task:"}, SCHEMA, 1),
                                 threading.Event()):
                pass

    def unload(self) -> None:
        for _ in self._lines("/api/generate", {"model": self.cfg.name, "keep_alive": 0}, threading.Event()):
            pass

    def prepare(self) -> None:
        """Open the connection while the user is still speaking."""
        with self._lock:
            if not self.online or self._idle:
                return
        conn = self._connect()
        try:
            conn.connect()
        except (OSError, http.client.HTTPException):
            return  # the real request will report it
        self._keep(conn)

    def list_models(self) -> list[str]:
        data = _json(b"".join(self._lines("/models" if self.online else "/api/tags", None, threading.Event())))
        items = data.get("data") or data.get("models") or []
        return sorted(str(m.get("id") or m.get("name")).removeprefix("models/") for m in items)

    # --- connection ---

    def _connect(self) -> http.client.HTTPConnection:
        url = urlparse(self.cfg.base_url)
        cls = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
        timeout = 60 if self.online else self.cfg.timeout
        proxy = system_proxy(url) if self.online else None
        if proxy:
            conn = cls(*proxy, timeout=timeout)
            conn.set_tunnel(url.hostname, url.port or 443)
            return conn
        return cls(url.hostname, url.port, timeout=timeout)

    def _keep(self, conn) -> None:
        with self._lock:
            old, self._idle = self._idle, conn
        if old:
            old.close()

    def _lines(self, path: str, body: dict | None, cancel: threading.Event) -> Iterator[bytes]:
        """Send a request and yield the reply line by line. Runs in a worker thread so that 'stop' takes effect at
        once; closing the socket also makes Ollama stop computing."""
        url = urlparse(self.cfg.base_url)
        headers = {"Content-Type": "application/json"}
        if self.online and self._key:
            headers["Authorization"] = f"Bearer {self._key}"
        payload = json.dumps(body) if body is not None else None
        replies: queue.Queue = queue.Queue()
        state: dict = {"over": False}

        def work():
            with self._lock:
                conn, self._idle = self._idle, None
            reused = conn is not None
            while True:
                conn = conn or self._connect()
                started = False
                try:
                    if conn.sock is None:
                        conn.connect()
                    state["sock"] = conn.sock
                    conn.request("POST" if payload else "GET", url.path.rstrip("/") + path, payload, headers)
                    r = conn.getresponse()
                    started = True
                    if r.status != 200:
                        text = r.read().decode("utf-8", "replace")
                        replies.put(ModelError(f"model server answered {r.status}: {text[:300]}"))
                    else:
                        for line in r:
                            replies.put(line)
                    if r.will_close or state["over"]:
                        conn.close()
                    else:
                        self._keep(conn)
                    replies.put(None)
                    return
                except (OSError, http.client.HTTPException) as e:
                    conn.close()
                    if reused and not started and not state["over"]:
                        conn, reused = None, False  # it had gone stale: try once more with a new one
                        continue
                    replies.put(ModelError(f"can't reach the model at {self.cfg.base_url}: {e!r}"))
                    return

        threading.Thread(target=work, daemon=True).start()
        finished = False
        try:
            while True:
                if cancel.is_set():
                    raise Cancelled
                try:
                    item = replies.get(timeout=0.03)
                except queue.Empty:
                    continue
                if item is None or isinstance(item, Exception):
                    finished = True
                    if item:
                        raise item
                    return
                yield item
        finally:
            if not finished:  # stopped early: hang up
                state["over"] = True
                if sock := state.get("sock"):
                    try:
                        sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass


def _json(text: bytes) -> dict:
    try:
        data = json.loads(text)
    except ValueError:
        raise ModelError("the model server did not send JSON") from None
    if isinstance(data, list) and data:
        data = data[0]
    return data if isinstance(data, dict) else {}
