from __future__ import annotations

from typing import Optional

from core.models import AppSettings, VlessConfig, ConnectionMode


class ConfigGenerator:
    def __init__(
        self,
        profile: VlessConfig,
        settings: Optional[AppSettings] = None,
    ):
        self.profile = profile.clean()
        self.settings = (settings or AppSettings(profile=self.profile)).clean()

    def _proxy_outbound(self) -> dict:
        p = self.profile
        return {
            "tag": "proxy",
            "protocol": "vless",
            "settings": {
                "address": p.server_ip,
                "port": p.port,
                "id": p.uuid,
                "encryption": "none",
                "flow": p.flow,
            },
            "streamSettings": {
                "network": "tcp",
                "security": "reality",
                "realitySettings": {
                    "serverName": p.sni,
                    "fingerprint": p.fingerprint,
                    "password": p.public_key,
                    "shortId": p.short_id,
                    "spiderX": p.spider_x,
                },
            },
        }

    def _direct_outbound(self) -> dict:
        return {"tag": "direct", "protocol": "freedom", "settings": {}}

    def _block_outbound(self) -> dict:
        return {"tag": "block", "protocol": "blackhole", "settings": {}}

    def generate_client_config(self, mode: Optional[str] = None) -> dict:
        s = self.settings
        mode_val = mode or s.mode.value

        rules: list[dict] = []

        if s.block_quic:
            rules.append(
                {
                    "type": "field",
                    "network": "udp",
                    "port": "443",
                    "outboundTag": "block",
                }
            )

        if s.bypass_lan:
            rules.append(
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
                }
            )

        base = {
            "log": {"loglevel": s.log_level},
            "dns": {"servers": ["1.1.1.1", "8.8.8.8"]},
            "outbounds": [
                self._proxy_outbound(),
                self._direct_outbound(),
                self._block_outbound(),
            ],
            "routing": {
                "domainStrategy": "AsIs",
                "rules": rules,
            },
        }

        if mode_val == ConnectionMode.TUN.value:
            base["inbounds"] = [
                {
                    "tag": "tun-in",
                    "protocol": "tun",
                    "settings": {
                        "name": s.tun_name,
                        "mtu": s.tun_mtu,
                        "gateway": ["10.0.0.1/24"],
                        "autoSystemRoutingTable": ["0.0.0.0/0"],
                        "autoOutboundsInterface": "auto",
                    },
                }
            ]
        else:
            base["inbounds"] = [
                {
                    "tag": "socks-in",
                    "listen": "127.0.0.1",
                    "port": s.socks_port,
                    "protocol": "socks",
                    "settings": {"auth": "noauth", "udp": True},
                },
                {
                    "tag": "http-in",
                    "listen": "127.0.0.1",
                    "port": s.http_port,
                    "protocol": "http",
                    "settings": {},
                },
            ]

        return base