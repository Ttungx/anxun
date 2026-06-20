#!/usr/bin/env python3
"""
诊断脚本：量化训练侧(文本解析)与推理侧(raw-bytes手写解析)在同一真实包上的
32维特征差异。

做法：从演示 pcap 读出一个真实包，用 scapy 还原其字段，
  (A) 合成 TrafficLLM <packet>: 文本 → extract_features_from_packet_text（训练路径）
  (B) 用推理侧 extract_unified_features 的手写 bytes 解析逻辑（推理路径）
逐维对比，并最终跑进 SVM 模型看预测是否一致。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scapy.all import PcapReader, IP, TCP, UDP

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services" / "svm-filter-service"))
sys.path.insert(0, str(ROOT / "services" / "edge-agent"))

from feature_extractor import (  # noqa: E402
    FEATURE_NAMES,
    extract_features_from_packet_text,
    extract_features_from_flow,
    features_to_dict,
)
import joblib  # noqa: E402


def scapy_pkt_to_trafficllm_text(pkt) -> str:
    """把 scapy 包还原成 TrafficLLM <packet>: 文本（只含我们用到的字段）。"""
    ip = pkt[IP]
    fields = []
    fields.append(f"frame.len: {len(pkt)}")
    fields.append(f"frame.time_delta: 0.000000000")
    fields.append(f"ip.version: 4")
    fields.append(f"ip.hdr_len: {ip.ihl * 4}")
    fields.append(f"ip.len: {ip.len}")
    fields.append(f"ip.id: 0x{ip.id:08x}")
    fields.append(f"ip.flags: 0x{int(ip.flags):08x}")
    fields.append(f"ip.flags.df: {1 if int(ip.flags) & 0x40 else 0}")
    fields.append(f"ip.ttl: {ip.ttl}")
    fields.append(f"ip.proto: {int(ip.proto)}")
    fields.append(f"ip.src: {ip.src}")
    fields.append(f"ip.dst: {ip.dst}")
    if pkt.haslayer(TCP):
        t = pkt[TCP]
        fields.append(f"tcp.srcport: {int(t.sport)}")
        fields.append(f"tcp.dstport: {int(t.dport)}")
        fields.append(f"tcp.len: {len(t.payload)}")
        fields.append(f"tcp.hdr_len: {t.dataofs * 4}")
        f = int(t.flags)
        fields.append(f"tcp.flags: 0x{f:08x}")
        fields.append(f"tcp.flags.syn: {1 if f & 0x02 else 0}")
        fields.append(f"tcp.flags.ack: {1 if f & 0x10 else 0}")
        fields.append(f"tcp.flags.push: {1 if f & 0x08 else 0}")
        fields.append(f"tcp.flags.reset: {1 if f & 0x04 else 0}")
        fields.append(f"tcp.flags.fin: {1 if f & 0x01 else 0}")
        fields.append(f"tcp.window_size: {int(t.window)}")
    elif pkt.haslayer(UDP):
        u = pkt[UDP]
        fields.append(f"udp.srcport: {int(u.sport)}")
        fields.append(f"udp.dstport: {int(u.dport)}")
    body = ", ".join(fields)
    return "Given the following traffic data <packet> ... <packet>: " + body


def scapy_pkt_to_inference_dict(pkt) -> dict:
    """复刻 flow_processor.extract_unified_features 的手写 bytes 解析逻辑，
    针对单个 scapy 包。"""
    raw = bytes(pkt)
    protocol = "TCP" if pkt.haslayer(TCP) else ("UDP" if pkt.haslayer(UDP) else "Other")
    is_tcp = protocol == "TCP"
    is_udp = protocol == "UDP"
    ip_proto = 6 if is_tcp else (17 if is_udp else 0)
    if is_tcp:
        src_port = int(pkt[TCP].sport)
        dst_port = int(pkt[TCP].dport)
    elif is_udp:
        src_port = int(pkt[UDP].sport)
        dst_port = int(pkt[UDP].dport)
    else:
        src_port = dst_port = 0

    tcp_flags = int(pkt[TCP].flags) if is_tcp else 0
    flag_syn = (tcp_flags & 0x02) >> 1
    flag_ack = (tcp_flags & 0x10) >> 4
    flag_fin = tcp_flags & 0x01
    flag_rst = (tcp_flags & 0x04) >> 2
    flag_psh = (tcp_flags & 0x08) >> 3

    size = len(pkt)
    ip_off = 0
    if len(raw) >= 14 and (raw[14] & 0xF0) == 0x40:
        ip_off = 14

    frame_len = float(size)
    ip_len = frame_len
    ip_ttl = 64.0
    ip_id_norm = 0.0
    df = 0.0
    tcp_len = 0.0
    hdr_len = 0.0
    window_size = 0.0
    dst_ip = pkt[IP].dst if pkt.haslayer(IP) else ""

    if len(raw) >= ip_off + 20 and (raw[ip_off] & 0xF0) == 0x40:
        ip_hdr = raw[ip_off:]
        ihl = (ip_hdr[0] & 0x0F) * 4
        ip_len = float((ip_hdr[2] << 8) | ip_hdr[3])
        ip_id = (ip_hdr[4] << 8) | ip_hdr[5]
        ip_id_norm = min(ip_id / 65535.0, 1.0)
        df = 1.0 if (ip_hdr[6] & 0x40) else 0.0
        ip_ttl = float(ip_hdr[8])
        if is_tcp and len(ip_hdr) >= ihl + 20:
            tcp_hdr = ip_hdr[ihl:]
            dataofs = ((tcp_hdr[12] >> 4) & 0x0F) * 4
            hdr_len = float(dataofs)
            window_size = float((tcp_hdr[14] << 8) | tcp_hdr[15])
            tcp_len = float(max(len(ip_hdr) - ihl - dataofs, 0))
        elif is_udp and len(ip_hdr) >= ihl + 8:
            udp_hdr = ip_hdr[ihl:]
            udp_len = (udp_hdr[4] << 8) | udp_hdr[5]
            tcp_len = float(max(udp_len - 8, 0))

    return {
        "frame_len": frame_len, "ip_len": ip_len, "tcp_len": tcp_len,
        "ip_ttl": ip_ttl, "ip_proto": float(ip_proto),
        "is_tcp": float(is_tcp), "is_udp": float(is_udp),
        "src_port": int(src_port), "dst_port": int(dst_port),
        "window_size": window_size, "hdr_len": hdr_len,
        "syn": float(flag_syn), "ack": float(flag_ack),
        "push": float(flag_psh), "fin": float(flag_fin), "rst": float(flag_rst),
        "df": df, "ip_id": ip_id_norm, "dst_ip": dst_ip, "time_delta": 0.0,
    }


def main():
    pcaps = [
        ("data/test_traffic/demo_show/Miuref_0.05.pcap", "Miuref", 1),
        ("data/test_traffic/demo_show/Gmail.pcap", "Gmail", 0),
        ("data/test_traffic/demo_show/Tinba.pcap", "Tinba", 1),
    ]

    model_dir = ROOT / "services" / "svm-filter-service" / "models" / "saved"
    model = joblib.load(model_dir / "svm_model.pkl")
    scaler = joblib.load(model_dir / "scaler.pkl")

    for pcap_path, name, expected_label in pcaps:
        print("\n" + "=" * 72)
        print(f"PCAP: {pcap_path}  (label={name}, expected_anomaly={expected_label})")
        print("=" * 72)
        count_train_pos = count_train_neg = count_inf_pos = count_inf_neg = 0
        train_inf_disagree = 0
        n_shown = 0
        max_dim_gap = np.zeros(len(FEATURE_NAMES))
        n_packets = 0
        with PcapReader(str(ROOT / pcap_path)) as r:
            for pkt in r:
                if not pkt.haslayer(IP):
                    continue
                n_packets += 1
                if n_packets > 4000:
                    break
                # 跳过非 TCP/UDP 以聚焦主路径
                if not (pkt.haslayer(TCP) or pkt.haslayer(UDP)):
                    continue

                text = scapy_pkt_to_trafficllm_text(pkt)
                feat_train = extract_features_from_packet_text(text)
                d_inf = scapy_pkt_to_inference_dict(pkt)
                feat_inf = extract_features_from_flow([d_inf])

                if feat_train is None or feat_inf is None:
                    continue

                gap = np.abs(feat_train - feat_inf)
                max_dim_gap = np.maximum(max_dim_gap, gap)

                pred_train = int(model.predict(scaler.transform(feat_train.reshape(1, -1)))[0])
                pred_inf = int(model.predict(scaler.transform(feat_inf.reshape(1, -1)))[0])

                if pred_train == 1: count_train_pos += 1
                else: count_train_neg += 1
                if pred_inf == 1: count_inf_pos += 1
                else: count_inf_neg += 1
                if pred_train != pred_inf:
                    train_inf_disagree += 1
                    if n_shown < 3:
                        print(f"\n  [predict disagreement] packet #{n_packets}")
                        print(f"      train(text)->{pred_train}   inference(bytes)->{pred_inf}")
                        for i, fn in enumerate(FEATURE_NAMES):
                            if abs(feat_train[i] - feat_inf[i]) > 1e-6:
                                print(f"        {fn:24s} train={feat_train[i]:12.3f}  inf={feat_inf[i]:12.3f}  Δ={feat_train[i]-feat_inf[i]:+.3f}")
                        n_shown += 1

        total = count_train_pos + count_train_neg
        print(f"\n  packets scanned: {n_packets} (TCP/UDP)")
        print(f"  TRAIN(text) path  -> anomaly={count_train_pos} ({100*count_train_pos/total:.1f}%)  normal={count_train_neg} ({100*count_train_neg/total:.1f}%)")
        print(f"  INFERENCE(bytes)  -> anomaly={count_inf_pos} ({100*count_inf_pos/total:.1f}%)  normal={count_inf_neg} ({100*count_inf_neg/total:.1f}%)")
        print(f"  predict disagreements (train vs inf): {train_inf_disagree} / {total}")
        print(f"  max per-dim |Δfeature| across packets:")
        for i, fn in enumerate(FEATURE_NAMES):
            if max_dim_gap[i] > 1e-6:
                print(f"      {fn:24s} max_gap={max_dim_gap[i]:12.4f}")


if __name__ == "__main__":
    main()
