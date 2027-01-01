from __future__ import annotations

import sys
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

    def _dns_outbound(self) -> dict:
        return {
            "tag": "dns-out",
            "protocol": "dns",
            "settings": {
                "network": "tcp,udp",
                "hijack": True,
            },
        }

    def _build_dns_config(self) -> dict:
        return {
            "servers": [
                {
                    "address": "tcp://1.1.1.1",
                    "port": 53,
                    "skipFallback": True,
                },
                {
                    "address": "tcp://8.8.8.8",
                    "port": 53,
                    "skipFallback": True,
                },
            ],
            "queryStrategy": "UseIPv4",
        }

    def _build_routing_rules(self) -> list[dict]:
        s = self.settings
        rules: list[dict] = []

        # 1. TUN gateway / DNS route (fixes "no route to 10.0.0.2:53" for autoSystemDnsToGateway)
        rules.append(
            {
                "type": "field",
                "ip": ["10.0.0.1/32", "10.0.0.2/32"],
                "port": "53",
                "outboundTag": "dns-out",
            }
        )

        # 2. Hijack all OS DNS queries (UDP/TCP 53) to Xray internal DNS
        rules.append(
            {
                "type": "field",
                "port": "53",
                "network": "udp,tcp",
                "outboundTag": "dns-out",
            }
        )

        # 3. Block QUIC (UDP/443) to force TCP/HTTP2 in browsers
        if s.block_quic:
            rules.append(
                {
                    "type": "field",
                    "network": "udp",
                    "port": "443",
                    "outboundTag": "block",
                }
            )

        # 4. Bypass private LAN ranges (after DNS hijack so router DNS isn't leaked)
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

        return rules

    def generate_client_config(self, mode: Optional[str] = None) -> dict:
        s = self.settings
        mode_val = mode or s.mode.value

        base = {
            "log": {"loglevel": s.log_level},
            "dns": self._build_dns_config(),
            "outbounds": [
                self._proxy_outbound(),
                self._direct_outbound(),
                self._block_outbound(),
                self._dns_outbound(),
            ],
            "routing": {
                "domainStrategy": "AsIs",
                "rules": self._build_routing_rules(),
            },
        }

        if mode_val == ConnectionMode.TUN.value:
            tun_settings = {
                "name": s.tun_name,
                "mtu": s.tun_mtu,
                "gateway": ["10.0.0.1/24"],
                "autoSystemRoutingTable": ["0.0.0.0/0"],
                "autoOutboundsInterface": "auto",
                "dns": ["1.1.1.1", "8.8.8.8"],
            }

            # autoSystemDnsToGateway работает только в Linux/FreeBSD
            if sys.platform.startswith("linux") or sys.platform.startswith("freebsd"):
                tun_settings["autoSystemDnsToGateway"] = True

            # Защита от утечек DNS на Windows
            if sys.platform.startswith("win"):
                tun_settings["autoSystemWfpBlockLeak"] = ["dns", "misconfigtun"]

            base["inbounds"] = [
                {
                    "tag": "tun-in",
                    "protocol": "tun",
                    "settings": tun_settings,
                    "sniffing": {
                        "enabled": True,
                        "destOverride": ["http", "tls", "quic"],
                        "routeOnly": False,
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