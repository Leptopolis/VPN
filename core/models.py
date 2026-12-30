from __future__ import annotations

import base64
import json
import re
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse, parse_qs, unquote, urlencode


class ConnectionMode(str, Enum):
    PROXY = "proxy"
    TUN = "tun"


def _clean_token(value: str) -> str:
    """Убирает пробелы, переносы строк и случайные символы при вставке."""
    if not value:
        return ""
    return "".join(str(value).split())


def _is_valid_base64url_32bytes(key: str) -> bool:
    """
    Проверяет, что ключ X25519 (Reality publicKey/password)
    является корректным base64url без padding и декодируется в 32 байта.
    """
    if not key:
        return False
    # Допустимые символы base64url: A-Z, a-z, 0-9, '-', '_'
    if not re.fullmatch(r"[A-Za-z0-9_-]+", key):
        return False
    # X25519 public key в base64url без '=' обычно 43 символа
    if len(key) not in (43, 44):
        return False
    padded = key + "=" * ((4 - len(key) % 4) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        return len(raw) == 32
    except Exception:
        return False


def _is_valid_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
        return True
    except Exception:
        return False


def _is_valid_short_id(value: str) -> bool:
    """
    ShortId в Reality: hex-строка длиной от 0 до 16 символов (8 байт),
    обычно 8 или 16 hex-символов. Пустая строка тоже допустима.
    """
    if value == "":
        return True
    if len(value) > 16 or len(value) % 2 != 0:
        return False
    return re.fullmatch(r"[0-9a-fA-F]+", value) is not None


@dataclass
class VlessConfig:
    server_ip: str
    port: int = 443
    uuid: str = ""
    public_key: str = ""
    short_id: str = ""
    sni: str = "www.sony.com"
    flow: str = "xtls-rprx-vision"
    fingerprint: str = "chrome"
    spider_x: str = "/"
    name: str = "My-VPN"

    def clean(self) -> "VlessConfig":
        """Нормализует поля: удаляет пробелы, лишние символы, приводит типы."""
        self.server_ip = _clean_token(self.server_ip)
        self.uuid = _clean_token(self.uuid).lower()
        self.public_key = _clean_token(self.public_key)
        self.short_id = _clean_token(self.short_id).lower()
        self.sni = _clean_token(self.sni) or "www.sony.com"
        self.flow = _clean_token(self.flow) or "xtls-rprx-vision"
        self.fingerprint = _clean_token(self.fingerprint) or "chrome"
        self.spider_x = self.spider_x.strip() or "/"
        try:
            self.port = int(self.port)
        except (TypeError, ValueError):
            self.port = 443
        return self

    def validate(self) -> list[str]:
        """Возвращает список ошибок. Пустой список — всё корректно."""
        errors: list[str] = []
        self.clean()

        if not self.server_ip:
            errors.append("Не указан IP или домен сервера.")
        elif " " in self.server_ip:
            errors.append("IP/домен сервера не должен содержать пробелы.")

        if not (1 <= self.port <= 65535):
            errors.append("Порт должен быть в диапазоне 1–65535.")

        if not _is_valid_uuid(self.uuid):
            errors.append("UUID имеет неверный формат.")

        if not _is_valid_base64url_32bytes(self.public_key):
            errors.append(
                "Public Key (pbk) должен быть base64url-строкой на 43 символа "
                "(32 байта). Проверьте, что скопировали именно Password/PublicKey."
            )

        if not _is_valid_short_id(self.short_id):
            errors.append(
                "Short ID (sid) должен быть hex-строкой чётной длины до 16 символов."
            )

        if not self.sni:
            errors.append("Не указан SNI.")

        if not self.flow:
            errors.append("Не указан flow (обычно xtls-rprx-vision).")

        return errors

    def is_valid(self) -> bool:
        return len(self.validate()) == 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self.clean())

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "VlessConfig":
        return cls(
            server_ip=str(data.get("server_ip", data.get("ip", ""))),
            port=int(data.get("port", 443) or 443),
            uuid=str(data.get("uuid", "")),
            public_key=str(data.get("public_key", data.get("pbk", ""))),
            short_id=str(data.get("short_id", data.get("sid", ""))),
            sni=str(data.get("sni", "www.sony.com")),
            flow=str(data.get("flow", "xtls-rprx-vision")),
            fingerprint=str(data.get("fingerprint", "chrome")),
            spider_x=str(data.get("spider_x", "/")),
            name=str(data.get("name", "My-VPN")),
        ).clean()

    def to_vless_link(self) -> str:
        """Формирует стандартную VLESS-ссылку для импорта/шеринга."""
        self.clean()
        query = {
            "encryption": "none",
            "flow": self.flow,
            "security": "reality",
            "sni": self.sni,
            "fp": self.fingerprint,
            "pbk": self.public_key,
            "sid": self.short_id,
            "spiderX": self.spider_x,
            "type": "tcp",
        }
        qs = urlencode(query, safe="-._~")
        return f"vless://{self.uuid}@{self.server_ip}:{self.port}?{qs}#{self.name}"

    @classmethod
    def from_vless_link(cls, link: str, name: Optional[str] = None) -> "VlessConfig":
        link = link.strip()
        if not link.startswith("vless://"):
            raise ValueError("Ссылка должна начинаться с vless://")

        parsed = urlparse(link)
        qs = parse_qs(parsed.query)

        def get_val(key: str, default: str = "") -> str:
            return qs.get(key, [default])[0]

        fragment = unquote(parsed.fragment or "")
        cfg = cls(
            server_ip=parsed.hostname or "",
            port=parsed.port or 443,
            uuid=unquote(parsed.username or ""),
            public_key=get_val("pbk"),
            short_id=get_val("sid"),
            sni=get_val("sni", "www.sony.com"),
            flow=get_val("flow", "xtls-rprx-vision"),
            fingerprint=get_val("fp", "chrome"),
            spider_x=get_val("spiderX", "/"),
            name=name or fragment or "My-VPN",
        ).clean()

        errors = cfg.validate()
        if errors:
            raise ValueError("; ".join(errors))
        return cfg


@dataclass
class AppSettings:
    profile: VlessConfig = field(default_factory=lambda: VlessConfig(server_ip=""))
    mode: ConnectionMode = ConnectionMode.PROXY
    socks_port: int = 10808
    http_port: int = 10809
    auto_connect: bool = False
    block_quic: bool = True
    bypass_lan: bool = True
    enable_ipv6: bool = False
    log_level: str = "warning"
    tun_name: str = "tun0"
    tun_mtu: int = 1400

    def clean(self) -> "AppSettings":
        self.profile.clean()
        if isinstance(self.mode, str):
            try:
                self.mode = ConnectionMode(self.mode)
            except ValueError:
                self.mode = ConnectionMode.PROXY
        try:
            self.socks_port = int(self.socks_port)
            self.http_port = int(self.http_port)
            self.tun_mtu = int(self.tun_mtu)
        except (TypeError, ValueError):
            self.socks_port, self.http_port, self.tun_mtu = 10808, 10809, 1400
        self.log_level = (self.log_level or "warning").lower()
        self.tun_name = self.tun_name.strip() or "tun0"
        return self

    def to_dict(self) -> Dict[str, Any]:
        self.clean()
        return {
            "profile": self.profile.to_dict(),
            "mode": self.mode.value,
            "socks_port": self.socks_port,
            "http_port": self.http_port,
            "auto_connect": self.auto_connect,
            "block_quic": self.block_quic,
            "bypass_lan": self.bypass_lan,
            "enable_ipv6": self.enable_ipv6,
            "log_level": self.log_level,
            "tun_name": self.tun_name,
            "tun_mtu": self.tun_mtu,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppSettings":
        profile_data = data.get("profile") or {}
        return cls(
            profile=VlessConfig.from_dict(profile_data),
            mode=ConnectionMode(data.get("mode", ConnectionMode.PROXY.value)),
            socks_port=int(data.get("socks_port", 10808)),
            http_port=int(data.get("http_port", 10809)),
            auto_connect=bool(data.get("auto_connect", False)),
            block_quic=bool(data.get("block_quic", True)),
            bypass_lan=bool(data.get("bypass_lan", True)),
            enable_ipv6=bool(data.get("enable_ipv6", False)),
            log_level=str(data.get("log_level", "warning")),
            tun_name=str(data.get("tun_name", "tun0")),
            tun_mtu=int(data.get("tun_mtu", 1400)),
        ).clean()

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)
        try:
            path.chmod(0o600)
        except OSError:
            pass

    @classmethod
    def load(cls, path: Path) -> "AppSettings":
        path = Path(path)
        if not path.exists():
            return cls()
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return cls.from_dict(data)
        except Exception:
            return cls()