#!/usr/bin/env python3
"""
离线验证：方案B——流级多包投票。

策略（逐流）：
  对截断流里的每个包（最多 max_packets 个）各算单包特征 + SVM 预测，
  该流的"异常得分" = 预测为异常的包占比。
  流判定：异常占比 >= threshold 判恶意，否则正常。

  另外对比：
   - 仅用载荷包投票（排除 SYN/FIN 等控制包的噪声）
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import joblib
from scapy.all import PcapReader, IP, TCP, UDP

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "svm-filter-service"))
from feature_extractor import extract_features_from_flow  # noqa: E402


def packet_to_dict(pkt) -> dict | None:
    if not pkt.haslayer(IP):
        return None
    raw = bytes(pkt)
    is_tcp = pkt.haslayer(TCP); is_udp = pkt.haslayer(UDP)
    ip_proto = 6 if is_tcp else (17 if is_udp else 0)
    if is_tcp:
        sp, dp = int(pkt[TCP].sport), int(pkt[TCP].dport)
    elif is_udp:
        sp, dp = int(pkt[UDP].sport), int(pkt[UDP].dport)
    else:
        sp = dp = 0
    tf = int(pkt[TCP].flags) if is_tcp else 0
    size = len(pkt)
    ip_off = 14 if (len(raw) >= 14 and (raw[14] & 0xF0) == 0x40) else 0
    ip_len = float(size); ip_ttl = 64.0; ip_id = 0.0; df = 0.0
    tcp_len = 0.0; hdr = 0.0; win = 0.0
    if len(raw) >= ip_off + 20 and (raw[ip_off] & 0xF0) == 0x40:
        ih = raw[ip_off:]; ihl = (ih[0] & 0x0F) * 4
        ip_len = float((ih[2] << 8) | ih[3]); ip_id = min(((ih[4] << 8) | ih[5]) / 65535.0, 1.0)
        df = 1.0 if (ih[6] & 0x40) else 0.0; ip_ttl = float(ih[8])
        if is_tcp and len(ih) >= ihl + 20:
            th = ih[ihl:]; do = ((th[12] >> 4) & 0xF) * 4; hdr = float(do)
            win = float((th[14] << 8) | th[15]); tcp_len = float(max(len(ih) - ihl - do, 0))
        elif is_udp and len(ih) >= ihl + 8:
            uh = ih[ihl:]; ulen = (uh[4] << 8) | uh[5]; tcp_len = float(max(ulen - 8, 0))
    return {
        "frame_len": float(size), "ip_len": ip_len, "tcp_len": tcp_len,
        "ip_ttl": ip_ttl, "ip_proto": float(ip_proto),
        "is_tcp": float(is_tcp), "is_udp": float(is_udp),
        "src_port": int(sp), "dst_port": int(dp),
        "window_size": win, "hdr_len": hdr,
        "syn": float((tf & 0x02) >> 1), "ack": float((tf & 0x10) >> 4),
        "push": float((tf & 0x08) >> 3), "fin": float(tf & 0x01),
        "rst": float((tf & 0x04) >> 2), "df": df, "ip_id": ip_id,
        "dst_ip": pkt[IP].dst, "time_delta": 0.0,
    }


def build_flows(pcap: str, max_packets: int = 10):
    flows = {}; order = []
    with PcapReader(pcap) as r:
        for pkt in r:
            d = packet_to_dict(pkt)
            if d is None or not (pkt.haslayer(TCP) or pkt.haslayer(UDP)):
                continue
            ip = pkt[IP]
            if pkt.haslayer(TCP):
                sp, dp = int(pkt[TCP].sport), int(pkt[TCP].dport); proto = "TCP"
            else:
                sp, dp = int(pkt[UDP].sport), int(pkt[UDP].dport); proto = "UDP"
            key = (frozenset([ip.src, ip.dst]), frozenset([sp, dp]), proto)
            if key not in flows:
                flows[key] = []; order.append(key)
            buf = flows[key]
            if len(buf) >= max_packets:
                continue
            buf.append(d)
    return [flows[k] for k in order if flows[k]]


def main():
    model_dir = ROOT / "services" / "svm-filter-service" / "models" / "saved"
    model = joblib.load(model_dir / "svm_model.pkl")
    scaler = joblib.load(model_dir / "scaler.pkl")

    pcaps = [
        ("data/test_traffic/demo_show/Miuref_0.05.pcap", "Miuref", 1),
        ("data/test_traffic/demo_show/Gmail.pcap", "Gmail", 0),
        ("data/test_traffic/demo_show/Tinba.pcap", "Tinba", 1),
    ]

    print("=" * 90)
    print("方案B 流级投票：对每流的多个包各预测，异常占比超阈值判恶意")
    print(f"{'pcap':20s} {'投票口径':16s} {'阈值':>5s} {'#flow':>6s} {'异常率':>7s} {'期望':>5s}")
    print("=" * 90)

    for pcap, name, exp in pcaps:
        flows = build_flows(str(ROOT / pcap))
        want = "高" if exp == 1 else "低"
        # 口径1：全部包投票
        for subset, label in [("all", "全部包"), ("payload", "仅载荷包")]:
            scores = []
            for pkts in flows:
                if subset == "payload":
                    cand = [p for p in pkts if p["tcp_len"] > 0]
                    cand = cand if cand else pkts
                else:
                    cand = pkts
                feats = np.array([extract_features_from_flow([{k: v for k, v in p.items()}]) for p in cand])
                preds = model.predict(scaler.transform(feats))
                scores.append(np.mean(preds == 1))
            scores = np.array(scores)
            for thr in [0.3, 0.5, 0.7]:
                rate = 100.0 * np.mean(scores >= thr)
                ok = "✅" if ((exp == 1 and rate > 80) or (exp == 0 and rate < 10)) else "⚠️"
                print(f"{name + '(' + pcap.split('/')[-1] + ')':20s} {label:16s} {thr:5.1f} {len(scores):6d} {rate:6.1f}% {want:>3s} {ok}")
        print("-" * 90)


if __name__ == "__main__":
    main()
