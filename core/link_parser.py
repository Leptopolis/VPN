from __future__ import annotations

import base64
import re
import uuid
from dataclasses import dataclass, asdict
from typing import Any, Dict, Mapping, Optional, Union
from urllib.parse import (
    urlparse,
    parse_qs,
    unquote,
    urlencode,
    quote,
)


VLESS_SCHEME = "vless"
DEFAULT_PORT = 443
DEFAULT_SNI = "www.sony.com"
DEFAULT_FLOW = "xtls-rprx-vision"
DEFAULT_FP = "chrome"
DEFAULT_SPIDER_X = "/"
DEFAULT_ENCRYPTION = "none"
DEFAULT_NETWORK = "tcp"
DEFAULT_SECURITY = "reality"

_VLESS_RE = re.compile(r"vless://[^\s'\"<>]+", re.IGNORECASE)
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_BASE64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_HEX_RE = re.compile(r"^[0-9a-fA-F]+$")


class VlessLinkError(ValueError):
    """Ошибка разбора или валидации VLESS-ссылки."""


@dataclass(frozen=True)
class ParsedVlessLink:
    server_ip: str
    port: int
    uuid: str
    public_key: str
    short_id: str = ""
    sni: str = DEFAULT_SNI
    flow: str = DEFAULT_FLOW
    fingerprint: str = DEFAULT_FP
    spider_x: str = DEFAULT_SPIDER_X
    name: str = "My-VPN"
    security: str = DEFAULT_SECURITY
    network: str = DEFAULT_NETWORK
    encryption: str = DEFAULT_ENCRYPTION

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def validate(self) -> list[str]:
        errors: list[str] = []

        if not self.server_ip:
            errors.append("Не указан адрес сервера.")
        elif any(ch.isspace() for ch in self.server_ip):
            errors.append("Адрес сервера содержит пробелы.")

        if not (1 <= self.port <= 65535):
            errors.append("Порт должен быть в диапазоне 1–65535.")

        if not _UUID_RE.match(self.uuid):
            errors.append("UUID имеет неверный формат.")

        if not is_valid_reality_public_key(self.public_key):
            errors.append(
                "Public Key (pbk/password) должен быть base64url-строкой "
                "из 43 символов (32 байта)."
            )

        if not is_valid_short_id(self.short_id):
            errors.append(
                "Short ID (sid) должен быть hex-строкой чётной длины до 16 символов."
            )

        if not self.sni:
            errors.append("Не указан SNI.")
        elif any(ch.isspace() for ch in self.sni):
            errors.append("SNI содержит пробелы.")

        if self.security.lower() != "reality":
            errors.append(f"Поддерживается только security=reality, получено: {self.security!r}.")

        if self.network.lower() not in ("tcp", "raw"):
            errors.append(f"Поддерживается только transport tcp/raw, получено: {self.network!r}.")

        if self.encryption.lower() != "none":
            errors.append(f"Для VLESS encryption должен быть none, получено: {self.encryption!r}.")

        if not self.flow:
            errors.append("Не указан flow (обычно xtls-rprx-vision).")

        return errors


def clean_token(value: Any) -> str:
    """Удаляет все пробелы, табы и переносы строк."""
    if value is None:
        return ""
    return "".join(str(value).split())


def is_valid_uuid(value: str) -> bool:
    value = clean_token(value)
    if not _UUID_RE.match(value):
        return False
    try:
        uuid.UUID(value)
        return True
    except ValueError:
        return False


def is_valid_reality_public_key(value: str) -> bool:
    """
    Проверяет base64url без padding, который декодируется ровно в 32 байта.
    Стандартный X25519 public key в base64url — 43 символа.
    """
    key = clean_token(value)
    if not key or not _BASE64URL_RE.match(key):
        return False
    if len(key) not in (43, 44):
        return False
    padded = key + "=" * ((4 - len(key) % 4) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        return len(raw) == 32
    except Exception:
        return False


def is_valid_short_id(value: str) -> bool:
    sid = clean_token(value)
    if sid == "":
        return True
    if len(sid) > 16 or len(sid) % 2 != 0:
        return False
    return bool(_HEX_RE.match(sid))


def extract_vless_link(text: str) -> str:
    """
    Извлекает первую VLESS-ссылку из произвольного текста
    (буфера обмена, лога, строки терминала).
    """
    if not text:
        raise VlessLinkError("Пустая строка: ссылка не найдена.")

    text = text.strip()
    if text.lower().startswith("vless://"):
        # Обрезаем возможные кавычки/пробелы по краям
        match = _VLESS_RE.search(text)
        if match:
            return match.group(0)

    match = _VLESS_RE.search(text)
    if not match:
        raise VlessLinkError("Ссылка vless:// не найдена во введённом тексте.")
    return match.group(0)


def _first(qs: Mapping[str, list[str]], *keys: str, default: str = "") -> str:
    for key in keys:
        values = qs.get(key)
        if values:
            val = values[0]
            if val is not None and str(val).strip() != "":
                return str(val)
    return default


def parse_vless_link(link: str, *, validate: bool = True) -> ParsedVlessLink:
    """
    Разбирает строку vless://... в объект ParsedVlessLink.
    При validate=True выбрасывает VlessLinkError, если параметры неполные/некорректные.
    """
    raw_link = extract_vless_link(link)

    try:
        parsed = urlparse(raw_link)
    except Exception as exc:
        raise VlessLinkError(f"Не удалось разобрать URL: {exc}") from exc

    if parsed.scheme.lower() != VLESS_SCHEME:
        raise VlessLinkError(f"Ожидалась схема vless://, получено: {parsed.scheme!r}.")

    server_ip = (parsed.hostname or "").strip()
    if server_ip:
        server_ip = unquote(server_ip)

    try:
        port = int(parsed.port or DEFAULT_PORT)
    except ValueError as exc:
        raise VlessLinkError("Порт в ссылке не является числом.") from exc

    user_uuid = clean_token(unquote(parsed.username or "")).lower()
    qs = parse_qs(parsed.query, keep_blank_values=True)

    public_key = clean_token(
        _first(qs, "pbk", "password", "publicKey", "public_key", default="")
    )
    short_id = clean_token(
        _first(qs, "sid", "shortId", "short_id", default="")
    ).lower()
    sni = clean_token(
        _first(qs, "sni", "serverName", "peer", default=DEFAULT_SNI)
    )
    flow = clean_token(
        _first(qs, "flow", default=DEFAULT_FLOW)
    ) or DEFAULT_FLOW
    fingerprint = clean_token(
        _first(qs, "fp", "fingerprint", default=DEFAULT_FP)
    ) or DEFAULT_FP
    spider_x = _first(qs, "spx", "spiderX", "spiderx", default=DEFAULT_SPIDER_X).strip() or DEFAULT_SPIDER_X
    network = clean_token(
        _first(qs, "type", "network", default=DEFAULT_NETWORK)
    ).lower() or DEFAULT_NETWORK
    security = clean_token(
        _first(qs, "security", default=DEFAULT_SECURITY)
    ).lower() or DEFAULT_SECURITY
    encryption = clean_token(
        _first(qs, "encryption", default=DEFAULT_ENCRYPTION)
    ).lower() or DEFAULT_ENCRYPTION

    fragment = unquote(parsed.fragment or "").strip()
    name = fragment or "My-VPN"

    result = ParsedVlessLink(
        server_ip=server_ip,
        port=port,
        uuid=user_uuid,
        public_key=public_key,
        short_id=short_id,
        sni=sni,
        flow=flow,
        fingerprint=fingerprint,
        spider_x=spider_x,
        name=name,
        security=security,
        network=network,
        encryption=encryption,
    )

    if validate:
        errors = result.validate()
        if errors:
            raise VlessLinkError("; ".join(errors))

    return result


def build_vless_link(
    data: Union[ParsedVlessLink, Mapping[str, Any], Any],
) -> str:
    """
    Собирает каноническую vless://-ссылку из объекта/словаря.
    Поддерживает ParsedVlessLink, VlessConfig и обычный dict.
    """
    if isinstance(data, ParsedVlessLink):
        d = data.to_dict()
    elif isinstance(data, Mapping):
        d = dict(data)
    else:
        d = {
            "server_ip": getattr(data, "server_ip", getattr(data, "ip", "")),
            "port": getattr(data, "port", DEFAULT_PORT),
            "uuid": getattr(data, "uuid", ""),
            "public_key": getattr(
                data, "public_key", getattr(data, "pbk", getattr(data, "password", ""))
            ),
            "short_id": getattr(data, "short_id", getattr(data, "sid", "")),
            "sni": getattr(data, "sni", DEFAULT_SNI),
            "flow": getattr(data, "flow", DEFAULT_FLOW),
            "fingerprint": getattr(data, "fingerprint", getattr(data, "fp", DEFAULT_FP)),
            "spider_x": getattr(data, "spider_x", getattr(data, "spiderX", DEFAULT_SPIDER_X)),
            "name": getattr(data, "name", "My-VPN"),
            "security": getattr(data, "security", DEFAULT_SECURITY),
            "network": getattr(data, "network", DEFAULT_NETWORK),
            "encryption": getattr(data, "encryption", DEFAULT_ENCRYPTION),
        }

    server_ip = clean_token(d.get("server_ip") or d.get("ip") or "")
    port = int(d.get("port") or DEFAULT_PORT)
    user_uuid = clean_token(d.get("uuid") or "").lower()
    public_key = clean_token(
        d.get("public_key") or d.get("pbk") or d.get("password") or ""
    )
    short_id = clean_token(d.get("short_id") or d.get("sid") or "").lower()
    sni = clean_token(d.get("sni") or DEFAULT_SNI)
    flow = clean_token(d.get("flow") or DEFAULT_FLOW)
    fingerprint = clean_token(d.get("fingerprint") or d.get("fp") or DEFAULT_FP)
    spider_x = str(d.get("spider_x") or d.get("spiderX") or DEFAULT_SPIDER_X).strip() or DEFAULT_SPIDER_X
    name = str(d.get("name") or "My-VPN").strip() or "My-VPN"
    security = clean_token(d.get("security") or DEFAULT_SECURITY).lower()
    network = clean_token(d.get("network") or d.get("type") or DEFAULT_NETWORK).lower()
    encryption = clean_token(d.get("encryption") or DEFAULT_ENCRYPTION).lower()

    host = f"[{server_ip}]" if ":" in server_ip and not server_ip.startswith("[") else server_ip

    query_pairs = [
        ("encryption", encryption),
        ("flow", flow),
        ("security", security),
        ("sni", sni),
        ("fp", fingerprint),
        ("pbk", public_key),
        ("sid", short_id),
        ("spx", spider_x),
        ("type", "tcp" if network in ("tcp", "raw") else network),
    ]
    query = urlencode(query_pairs, quote_via=quote, safe="-._~")

    return (
        f"vless://{quote(user_uuid, safe='')}@{host}:{port}"
        f"?{query}#{quote(name, safe='')}"
    )


def normalize_vless_link(link: str) -> str:
    """Возвращает очищенную и пересобранную ссылку."""
    parsed = parse_vless_link(link, validate=True)
    return build_vless_link(parsed)


# Быстрый CLI-тест без внешних зависимостей:
# python -m core.link_parser
if __name__ == "__main__":
    import json

    example_key = base64.urlsafe_b64encode(bytes(range(32))).decode("ascii").rstrip("=")
    example = (
        "vless://11111111-2222-4333-8444-555555555555@203.0.113.10:443"
        f"?encryption=none&flow=xtls-rprx-vision&security=reality"
        f"&sni=www.sony.com&fp=chrome&pbk={example_key}&sid=cab8aa42"
        f"&type=tcp#Example"
    )

    parsed = parse_vless_link(example)
    print(json.dumps(parsed.to_dict(), indent=2, ensure_ascii=False))
    print("Roundtrip:", build_vless_link(parsed))