from __future__ import annotations

import ipaddress
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path
from urllib.parse import urlparse


@dataclass
class ModelConfig:
    name: str = "qwen3-vl:4b-instruct"
    base_url: str = "http://127.0.0.1:11434"
    api_key_env: str = "FREEFALL_API_KEY"
    context: int = 8192
    vision: str = "auto"
    timeout: float = 400.0  # a cold start on a laptop processor takes minutes


@dataclass
class VoiceConfig:
    input: str = "ptt"
    ptt_key: str = "ctrl_r"
    wake_word: str = "computer"
    whisper: str = "parakeet"  # the speech model
    device: str = "auto"
    language: str = ""
    speak: bool = True


@dataclass
class AgentConfig:
    max_steps: int = 25
    settle: float = 0.25
    patience: float = 6.0  # for a button to appear while a page loads
    open_wait: float = 3.0  # at most this long for a new app to appear
    extra_risky_words: list[str] = field(default_factory=list)


@dataclass
class Config:
    mode: str = "offline"
    model: ModelConfig = field(default_factory=ModelConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)

    def validate(self) -> "Config":
        choices = [
            ("mode", self.mode, {"offline", "online"}),
            ("model.vision", self.model.vision, {"auto", "always", "never"}),
            ("voice.input", self.voice.input, {"ptt", "open"}),
        ]
        for name, value, allowed in choices:
            if value not in allowed:
                raise ValueError(f"{name} must be one of {sorted(allowed)}, not {value!r}")
        url = urlparse(self.model.base_url)
        if url.scheme not in ("http", "https") or not url.hostname:
            raise ValueError(f"model.base_url is not a valid URL: {self.model.base_url!r}")
        if self.mode == "offline" and not is_loopback(url.hostname):
            raise ValueError(f"offline mode only talks to this PC, but model.base_url is {url.hostname!r}")
        if self.mode == "online" and url.scheme != "https" and not is_loopback(url.hostname):
            raise ValueError("online mode requires an https model.base_url")
        return self


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _build(cls, data: dict, where: str):
    known = {f.name for f in fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"unknown setting(s) in {where}: {', '.join(sorted(unknown))}")
    return cls(**data)


def load(path: str | None = None) -> Config:
    file = Path(path) if path else Path("config.toml")
    if not file.exists():
        if path:
            raise FileNotFoundError(path)
        return Config().validate()
    data = tomllib.loads(file.read_text(encoding="utf-8"))
    data["model"] = _build(ModelConfig, data.get("model", {}), "[model]")
    data["voice"] = _build(VoiceConfig, data.get("voice", {}), "[voice]")
    data["agent"] = _build(AgentConfig, data.get("agent", {}), "[agent]")
    return _build(Config, data, "the top level").validate()
