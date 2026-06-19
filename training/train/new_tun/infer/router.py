from __future__ import annotations


TASK_RULES = [
    ("EVD", ("openvpn", "wireguard", "ipsec", "encrypted tunnel", "vpn")),
    ("TBD", ("tor", "onion", "obfs", "socks")),
    ("MDD", ("doh", "dns-over-https", "mozilla.cloudflare-dns", "dns query over https")),
    ("WAD", ("sql", "xss", "web attack", "http exploit", "csrf")),
    ("AAD", ("apt", "c2", "command-and-control", "lateral movement")),
    ("BND", ("botnet", "mirai", "irc bot", "beaconing")),
    ("EAC", ("app classification", "app id", "wechat", "youtube", "netflix")),
    ("WF", ("website fingerprint", "website fingerprinting", "page sequence")),
    ("CD", ("concept drift", "distribution shift", "drift")),
    ("MTD", ("malware", "payload signature", "trojan", "ransomware")),
]


def choose_task_code(text: str) -> tuple[str, float]:
    lower_text = text.lower()
    for task_code, keywords in TASK_RULES:
        if any(keyword in lower_text for keyword in keywords):
            if task_code in {"EVD", "TBD"}:
                return task_code, 0.9
            if task_code == "MDD":
                return task_code, 0.85
            return task_code, 0.8
    return "MTD", 0.5
