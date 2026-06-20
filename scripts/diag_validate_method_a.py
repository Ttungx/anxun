#!/usr/bin/env python3
"""
离线验证：方案A「取流的载荷包」能否消除 train/serve skew。

对比三种取包策略下，三个演示 pcap 的 SVM 异常率：
  - old:      flow.packets[0]            （当前线上：取流首包=SYN握手包）
  - payload:  流中第一个 PSH+ACK 且 payload 最大的包（方案A）
  - largest:  流中 payload 最大的包（兜底对比）

期望（训练集同源文本召回 100% 的对照）：
  Miuref / Tinba(恶意):  anomaly 占比应显著升高（接近训练集 ~100%）
  Gmail(正常):           anomaly 占比应显著下降（接近训练集 0%）
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import joblib
from scapy.all import PcapReader, IP, TCP, UDP

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "svm-filter-service"))
sys.path.insert(0, str(ROOT / "services" / "edge-agent"))

from feature_extractor import extract_features_from_flow  # noqa: E402


def packet_to_dict(pkt) -> dict | None:
    """把 scapy 包转成 canonical dict（复刻 extract_unified_features 的 bytes 解析）。"""
    if not pkt.haslayer(IP):
        return None
    raw = bytes(pkt)
    is_tcp = pkt.haslayer(TCP)
    is_udp = pkt.haslayer(UDP)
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
    ip_len = float(size)
    ip_ttl = 64.0
    ip_id = 0.0
    df = 0.0
    tcp_len = 0.0
    hdr = 0.0
    win = 0.0
    if len(raw) >= ip_off + 20 and (raw[ip_off] & 0xF0) == 0x40:
        ih = raw[ip_off:]
        ihl = (ih[0] & 0x0F) * 4
        ip_len = float((ih[2] << 8) | ih[3])
        ip_id = min(((ih[4] << 8) | ih[5]) / 65535.0, 1.0)
        df = 1.0 if (ih[6] & 0x40) else 0.0
        ip_ttl = float(ih[8])
        if is_tcp and len(ih) >= ihl + 20:
            th = ih[ihl:]
            do = ((th[12] >> 4) & 0x0F) * 4
            hdr = float(do)
            win = float((th[14] << 8) | th[15])
            tcp_len = float(max(len(ih) - ihl - do, 0))
        elif is_udp and len(ih) >= ihl + 8:
            uh = ih[ihl:]
            ulen = (uh[4] << 8) | uh[5]
            tcp_len = float(max(ulen - 8, 0))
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
        # 辅助字段（不进特征，仅供策略挑选）
        "_is_psh_ack": bool((tf & 0x08) and (tf & 0x10)) if is_tcp else False,
    }


def select_old(pkts):  # 当前线上：首包
    return pkts[0]


def select_payload(pkts):  # 方案A：第一个 PSH+ACK 中 payload 最大者；无则 payload 最大者；再无则首包
    psh_ack = [p for p in pkts if p["_is_psh_ack"]]
    if psh_ack:
        return max(psh_ack, key=lambda p: p["tcp_len"])
    with_payload = [p for p in pkts if p["tcp_len"] > 0]
    if with_payload:
        return max(with_payload, key=lambda p: p["tcp_len"])
    return pkts[0]


def select_largest(pkts):  # 兜底：payload 最大者
    with_payload = [p for p in pkts if p["tcp_len"] > 0]
    if with_payload:
        return max(with_payload, key=lambda p: p["tcp_len"])
    return pkts[0]


def build_flows(pcap: str, max_packets: int = 10, max_window: float = 60.0):
    """复刻 FlowProcessor 的流重组（双向归并 + 双重截断）。"""
    flows = {}
    order = []
    with PcapReader(pcap) as r:
        for pkt in r:
            d = packet_to_dict(pkt)
            if d is None or not (pkt.haslayer(TCP) or pkt.haslayer(UDP)):
                continue
            ip = pkt[IP]
            if pkt.haslayer(TCP):
                sp, dp = int(pkt[TCP].sport), int(pkt[TCP].dport)
                proto = "TCP"
            else:
                sp, dp = int(pkt[UDP].sport), int(pkt[UDP].dport)
                proto = "UDP"
            ep1 = (ip.src, sp)
            ep2 = (ip.dst, dp)
            key = (frozenset([ip.src, ip.dst]), frozenset([sp, dp]), proto)
            if key not in flows:
                flows[key] = []
                order.append(key)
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
        ("data/test_traffic/demo_show/Miuref_0.05.pcap", "Miuref", 1, "应≈100%"),
        ("data/test_traffic/demo_show/Gmail.pcap", "Gmail", 0, "应≈0%"),
        ("data/test_traffic/demo_show/Tinba.pcap", "Tinba", 1, "应≈100%"),
    ]
    strategies = [("old (packets[0])", select_old),
                  ("A: PSH+ACK payload", select_payload),
                  ("largest payload", select_largest)]

    print("=" * 88)
    print(f"{'pcap':28s} {'strategy':22s} {'#flows':>7s} {'anomaly':>8s} {'normal':>8s} {'异常率':>8s}")
    print("=" * 88)
    for pcap, name, expected, hint in pcaps:
        flows = build_flows(str(ROOT / pcap))
        for sname, sel in strategies:
            feats = []
            for pkts in flows:
                d = sel(pkts)
                d = {k: v for k, v in d.items() if k != "_is_psh_ack"}
                feats.append(extract_features_from_flow([d]))
            if not feats:
                continue
            X = np.array(feats)
            pred = model.predict(scaler.transform(X))
            pos = int(np.sum(pred == 1))
            neg = int(np.sum(pred == 0))
            rate = 100.0 * pos / len(pred)
            tag = f"({hint})" if sname.startswith("A") else ""
            print(f"{name + ' (' + pcap.split('/')[-1] + ')':28s} {sname:22s} {len(pred):7d} {pos:8d} {neg:8d} {rate:7.1f}% {tag}")
        print("-" * 88)


if __name__ == "__main__":
    main()
