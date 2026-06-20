#!/usr/bin/env python3
"""
离线验证：加强版方案A——流级取"大载荷PSH-ACK包"，无此类包的流保守判正常。

策略（逐流）：
  1. 在流的截断包里找 PSH+ACK 且 tcp_len>200 的包；
  2. 若找到：取其中 payload 最大者 → 单包特征 → SVM 预测（该流=预测值）；
  3. 若找不到（纯控制流/小包流）：该流保守判为 normal(0)，
     因为训练集里恶意样本几乎都有大载荷包，无大载荷的流缺乏恶意证据。

对比线上老策略（packets[0]）。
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

PAYLOAD_MIN = 200  # 训练集载荷包 payload 中位数 > 600；200 是保守下界


def packet_to_dict(pkt) -> dict | None:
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
        "_pa": bool((tf & 0x08) and (tf & 0x10)) if is_tcp else False,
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


def predict_old(model, scaler, pkts):
    d = pkts[0]
    d = {k: v for k, v in d.items() if not k.startswith("_")}
    x = extract_features_from_flow([d]).reshape(1, -1)
    return int(model.predict(scaler.transform(x))[0])


def predict_a2(model, scaler, pkts):
    # 优先 PSH+ACK 大载荷包；次选任意大载荷包；都没有则保守判 normal
    cand = [p for p in pkts if p["_pa"] and p["tcp_len"] >= PAYLOAD_MIN]
    if not cand:
        cand = [p for p in pkts if p["tcp_len"] >= PAYLOAD_MIN]
    if cand:
        d = max(cand, key=lambda p: p["tcp_len"])
        d = {k: v for k, v in d.items() if not k.startswith("_")}
        x = extract_features_from_flow([d]).reshape(1, -1)
        return int(model.predict(scaler.transform(x))[0])
    return 0  # 无大载荷包 → 保守判正常


def main():
    model_dir = ROOT / "services" / "svm-filter-service" / "models" / "saved"
    model = joblib.load(model_dir / "svm_model.pkl")
    scaler = joblib.load(model_dir / "scaler.pkl")

    pcaps = [
        ("data/test_traffic/demo_show/Miuref_0.05.pcap", "Miuref", 1),
        ("data/test_traffic/demo_show/Gmail.pcap", "Gmail", 0),
        ("data/test_traffic/demo_show/Tinba.pcap", "Tinba", 1),
    ]
    print("=" * 84)
    print(f"{'pcap':24s} {'strategy':18s} {'#flow':>6s} {'anom':>6s} {'norm':>6s} {'异常率':>7s} {'期望':>6s}")
    print("=" * 84)
    for pcap, name, exp in pcaps:
        flows = build_flows(str(ROOT / pcap))
        for sname, fn in [("old packets[0]", predict_old), ("A2 大载荷+保守", predict_a2)]:
            preds = [fn(model, scaler, pkts) for pkts in flows]
            preds = np.array(preds)
            pos = int(np.sum(preds == 1)); neg = int(np.sum(preds == 0))
            rate = 100.0 * pos / len(preds)
            want = "高" if exp == 1 else "低"
            ok = "✅" if ((exp == 1 and rate > 80) or (exp == 0 and rate < 10)) else "⚠️"
            print(f"{name + '(' + pcap.split('/')[-1] + ')':24s} {sname:18s} {len(preds):6d} {pos:6d} {neg:6d} {rate:6.1f}% {want:>4s} {ok}")
        print("-" * 84)


if __name__ == "__main__":
    main()
