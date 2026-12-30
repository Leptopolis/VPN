import json
from urllib.parse import urlparse, parse_qs, unquote


class ConfigGenerator:
    def __init__(
        self,
        server_ip: str,
        port: int,
        uuid: str,
        public_key: str,
        short_id: str,
        sni: str = "www.sony.com",
        flow: str = "xtls-rprx-vision",
        socks_port: int = 10808,
        http_port: int = 10809,
    ):
        self.server_ip = server_ip.strip()
        self.port = int(port)
        self.uuid = uuid.strip()
        self.public_key = "".join(public_key.split())
        self.short_id = "".join(short_id.split())
        self.sni = sni.strip() or "www.sony.com"
        self.flow = flow.strip() or "xtls-rprx-vision"
        self.socks_port = int(socks_port)
        self.http_port = int(http_port)

    def _proxy_outbound(self) -> dict:
        return {
            "tag": "proxy",
            "protocol": "vless",
            "settings": {
                "address": self.server_ip,
                "port": self.port,
                "id": self.uuid,
                "encryption": "none",
                "flow": self.flow,
            },
            "streamSettings": {
                "network": "tcp",
                "security": "reality",
                "realitySettings": {
                    "serverName": self.sni,
                    "fingerprint": "chrome",
                    "password": self.public_key,
                    "shortId": self.short_id,
                    "spiderX": "/",
                },
            },
        }

    def _direct_outbound(self) -> dict:
        return {
            "tag": "direct",
            "protocol": "freedom",
            "settings": {},
        }

    def _block_outbound(self) -> dict:
        return {
            "tag": "block",
            "protocol": "blackhole",
            "settings": {},
        }

    def generate_client_config(self, mode: str = "proxy") -> dict:
        # Общие правила: локальные сети — напрямую, QUIC (UDP/443) — блокируем
        routing_rules = [
            {
                "type": "field",
                "network": "udp",
                "port": "443",
                "outboundTag": "block",
            },
            {
                "type": "field",
                "ip": [
                    "10.0.0.0/8",
                    "172.16.0.0/12",
                    "192.168.0.0/16",
                    "127.0.0.0/8",
                    "169.254.0.0/16",
                ],
                "outboundTag": "direct",
            },
        ]

        if mode == "tun":
            return {
                "log": {"loglevel": "warning"},
                "dns": {
                    "servers": ["1.1.1.1", "8.8.8.8"]
                },
                "inbounds": [
                    {
                        "tag": "tun-in",
                        "protocol": "tun",
                        "settings": {
                            "name": "tun0",
                            "mtu": 1400,
                            "gateway": ["10.0.0.1/24"],
                            "autoSystemRoutingTable": ["0.0.0.0/0"],
                            "autoOutboundsInterface": "auto",
                        },
                    }
                ],
                "outbounds": [
                    self._proxy_outbound(),
                    self._direct_outbound(),
                    self._block_outbound(),
                ],
                "routing": {
                    "domainStrategy": "AsIs",
                    "rules": routing_rules,
                },
            }

        # Режим локального прокси (SOCKS5 + HTTP)
        return {
            "log": {"loglevel": "warning"},
            "dns": {
                "servers": ["1.1.1.1", "8.8.8.8"]
            },
            "inbounds": [
                {
                    "tag": "socks-in",
                    "listen": "127.0.0.1",
                    "port": self.socks_port,
                    "protocol": "socks",
                    "settings": {"auth": "noauth", "udp": True},
                },
                {
                    "tag": "http-in",
                    "listen": "127.0.0.1",
                    "port": self.http_port,
                    "protocol": "http",
                    "settings": {},
                },
            ],
            "outbounds": [
                self._proxy_outbound(),
                self._direct_outbound(),
                self._block_outbound(),
            ],
            "routing": {
                "domainStrategy": "AsIs",
                "rules": routing_rules,
            },
        }

    def config_to_json(self, config: dict = None, mode: str = "proxy") -> str:
        if config is None:
            config = self.generate_client_config(mode=mode)
        return json.dumps(config, indent=2, ensure_ascii=False)

    @staticmethod
    def parse_vless_link(link: str) -> dict:
        link = link.strip()
        if not link.startswith("vless://"):
            raise ValueError("Ссылка должна начинаться с vless://")

        parsed = urlparse(link)
        uuid = unquote(parsed.username or "")
        server_ip = parsed.hostname or ""
        port = parsed.port or 443
        qs = parse_qs(parsed.query)

        def get_val(key, default=""):
            return qs.get(key, [default])[0]

        return {
            "server_ip": server_ip,
            "port": port,
            "uuid": uuid,
            "public_key": get_val("pbk"),
            "short_id": get_val("sid"),
            "sni": get_val("sni", "www.sony.com"),
            "flow": get_val("flow", "xtls-rprx-vision"),
        }