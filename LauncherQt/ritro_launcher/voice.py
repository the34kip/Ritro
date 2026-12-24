"""Voice relay client for /api/launcher/voice/{room} (WebSocket, ADPCM frames).

Skeleton: connects to the Ritro relay, reports joined/left, relays binary frames
to a callback. Microphone capture + ADPCM codec are the next milestone; this
module already owns the connection lifecycle so the UI can show room state.

Auth: credentials travel in the first JSON message (``{"type": "auth", "token": ...}``
or ``"cookie"``), never in the WebSocket URL. ``api.voice_ws_url`` returns a string
subclass carrying ``auth_token`` / ``auth_cookie``.
"""
from __future__ import annotations

import json
import threading
from typing import Callable, Optional


class VoiceSession:
    def __init__(
        self,
        ws_url: str,
        on_status: Optional[Callable[[str], None]] = None,
        on_audio: Optional[Callable[[bytes], None]] = None,
    ):
        self.ws_url = ws_url
        self.on_status = on_status
        self.on_audio = on_audio
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._ws = None
        self._send_lock = threading.Lock()
        self.connected = False

    def _emit(self, text: str) -> None:
        if self.on_status:
            try:
                self.on_status(text)
            except Exception:
                pass

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        try:
            if self._ws is not None:
                self._ws.close()
        except Exception:
            pass

    def send_audio(self, frame: bytes) -> bool:
        ws = self._ws
        if ws is None or not self.connected or not frame:
            return False
        try:
            with self._send_lock:
                ws.send(frame)
            return True
        except Exception:
            return False

    def _auth_message(self) -> Optional[dict]:
        token = getattr(self.ws_url, "auth_token", "") or ""
        cookie = getattr(self.ws_url, "auth_cookie", "") or ""
        if token:
            return {"type": "auth", "token": token}
        if cookie:
            return {"type": "auth", "cookie": cookie}
        return None

    def _run(self) -> None:
        try:
            from websockets.sync.client import connect
        except Exception:
            self._emit("کتابخانه websockets نصب نیست؛ تماس صوتی در دسترس نیست.")
            return
        try:
            with connect(self.ws_url, open_timeout=8, close_timeout=2) as ws:
                self._ws = ws
                auth = self._auth_message()
                if auth is not None:
                    ws.send(json.dumps(auth))
                self.connected = True
                self._emit("به اتاق صوتی وصل شدی.")
                while not self._stop.is_set():
                    try:
                        msg = ws.recv(timeout=0.5)
                    except TimeoutError:
                        continue
                    except Exception:
                        break
                    if isinstance(msg, bytes):
                        if self.on_audio:
                            try:
                                self.on_audio(msg)
                            except Exception:
                                pass
                    else:
                        try:
                            info = json.loads(msg)
                        except ValueError:
                            info = {}
                        kind = info.get("type")
                        if kind == "joined":
                            self._emit(f"{info.get('name') or 'یک نفر'} به اتاق صوتی پیوست ({info.get('members')}).")
                        elif kind == "left":
                            self._emit(f"یک نفر اتاق صوتی را ترک کرد ({info.get('members')}).")
        except Exception as exc:
            self._emit(f"اتصال به اتاق صوتی برقرار نشد: {exc}")
        finally:
            self.connected = False
            self._ws = None
