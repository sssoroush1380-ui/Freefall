"""What the app remembers. The API key goes to Windows Credential Manager, never into the file."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from . import tinyasr
from .config import Config, ModelConfig, VoiceConfig

PROVIDERS = {
    "gemini": {"name": "Google Gemini", "url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "model": "gemini-flash-latest", "keys": "https://aistudio.google.com/apikey",
               "note": "Has a free tier with daily limits. Google may use free-tier data to improve its products."},
    "openrouter": {"name": "OpenRouter", "url": "https://openrouter.ai/api/v1",
                   "model": "openrouter/free", "keys": "https://openrouter.ai/keys",
                   "note": "One key for many models, some of them free with daily limits."},
    "openai": {"name": "OpenAI", "url": "https://api.openai.com/v1",
               "model": "", "keys": "https://platform.openai.com/api-keys",
               "note": "Pay per use. This is separate from a ChatGPT subscription."},
}


def folder() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home() / ".config") / "Freefall"


@dataclass
class Settings:
    ready: bool = False  # the welcome screen was completed
    mode: str = "offline"
    offline_model: str = "qwen3-vl:4b-instruct"
    provider: str = "gemini"
    online_model: str = "gemini-flash-latest"
    ptt_key: str = "ctrl_r"
    always_listen: bool = True   # just talk: no key, no click
    wake_word: bool = False      # with always_listen: only react to "computer, ..."
    speak: bool = True
    language: str = ""
    bar: str = "top"  # top, bottom, or free: where it was dragged to
    bar_x: int = 0    # the middle of the bar
    bar_y: int = 0    # its upper edge in the upper half of the screen, else its lower edge

    @classmethod
    def load(cls) -> "Settings":
        try:
            data = json.loads((folder() / "settings.json").read_text("utf-8"))
            known = {f.name: type(f.default) for f in fields(cls)}
            s = cls(**{k: v for k, v in data.items() if k in known and isinstance(v, known[k])})
        except (OSError, ValueError, AttributeError):
            return cls()
        if s.provider not in PROVIDERS:
            s.provider = "gemini"
        return s

    def save(self) -> None:
        folder().mkdir(parents=True, exist_ok=True)
        (folder() / "settings.json").write_text(json.dumps(asdict(self), indent=2), "utf-8")

    def config(self) -> Config:
        online = self.mode == "online"
        # Online, looking costs little and shows what window structure can't: games, pictures, videos.
        model = ModelConfig(name=self.online_model, base_url=PROVIDERS[self.provider]["url"], vision="always") if online \
            else ModelConfig(name=self.offline_model)
        voice = VoiceConfig(input="open" if self.always_listen else "ptt",
                            wake_word="computer" if self.wake_word else "", ptt_key=self.ptt_key,
                            whisper="parakeet" if self.language != "fa" else "tinyasr" if tinyasr.available("fa") else "small", speak=self.speak, language=self.language)
        return Config(mode=self.mode, model=model, voice=voice).validate()


def get_key(provider: str) -> str:
    import keyring
    try:
        return keyring.get_password("Freefall", provider) or ""
    except keyring.errors.KeyringError:
        return ""


def set_key(provider: str, key: str) -> None:
    import keyring
    keyring.set_password("Freefall", provider, key.strip())
