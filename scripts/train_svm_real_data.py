"""
Train SVM model on real USTC-TFC2016 traffic data.

Extracts the same 32-dim features that edge-agent's FlowProcessor produces,
then trains a LinearSVC model and saves it as svm_model.pkl.
"""

import os
import sys
import warnings
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
from scapy.all import IP, TCP, UDP, rdpcap
from sklearn.model_selection import cross_val_score
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC

warnings.filterwarnings("ignore")

# 仓库根：本脚本位于 <root>/scripts/，所以根是其父目录。
# 路径用相对仓库根表达，避免硬编码宿主绝对路径（原 WSL 写死 /root/anxun 在 Windows 下失效）。
# 可用环境变量 SVM_DATASET_DIR / SVM_OUTPUT_PATH 覆盖。
ROOT_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = Path(os.environ.get("SVM_DATASET_DIR", ROOT_DIR / "data/test_traffic/clone/USTC-TFC2016"))
OUTPUT_PATH = Path(os.environ.get("SVM_OUTPUT_PATH", ROOT_DIR / "services/svm-filter-service/models/svm_model.pkl"))

FEATURE_NAMES = [
    "avg_packet_len", "std_packet_len", "avg_ip_len", "std_ip_len",
    "avg_tcp_len", "std_tcp_len", "total_bytes", "avg_ttl",
    "ip_proto", "tcp_ratio", "udp_ratio", "other_proto_ratio",
    "avg_window_size", "std_window_size", "syn_count", "ack_count",
    "push_count", "fin_count", "rst_count", "avg_hdr_len",
    "total_duration", "avg_inter_arrival", "std_inter_arrival", "packet_rate",
    "src_port_entropy", "dst_port_entropy", "well_known_port_ratio", "high_port_ratio",
    "unique_dst_ip_count", "internal_ip_ratio", "df_flag_ratio", "avg_ip_id",
]

MAX_FLOWS_PER_FILE = 500
MIN_PACKETS_PER_FLOW = 3


def extract_features_from_flow(packets) -> dict | None:
    """Extract 32-dim features from a list of scapy packets (same flow)."""
    ip_packets = [p for p in packets if p.haslayer(IP)]
    if len(ip_packets) < MIN_PACKETS_PER_FLOW:
        return None

    n = len(ip_packets)
    sizes = [len(p) for p in ip_packets]
    timestamps = [float(p.time) for p in ip_packets]

    # Determine protocol
    first = ip_packets[0]
    is_tcp = first.haslayer(TCP)
    is_udp = first.haslayer(UDP)
    ip_proto = 6 if is_tcp else (17 if is_udp else 0)

    # Inter-arrival times
    iats = [timestamps[i] - timestamps[i - 1] for i in range(1, n)]

    # TCP flags
    if is_tcp:
        syns = sum(1 for p in ip_packets if p[TCP].flags.S)
        acks = sum(1 for p in ip_packets if p[TCP].flags.A)
        fins = sum(1 for p in ip_packets if p[TCP].flags.F)
        rsts = sum(1 for p in ip_packets if p[TCP].flags.R)
        pshs = sum(1 for p in ip_packets if p[TCP].flags.P)
        window_sizes = [p[TCP].window for p in ip_packets]
        tcp_hdr_lens = [p[TCP].dataofs * 4 if p[TCP].dataofs else 20 for p in ip_packets]
        tcp_lens = [len(p) - (p[IP].ihl * 4) - (p[TCP].dataofs * 4 if p[TCP].dataofs else 20) for p in ip_packets]
    else:
        syns = acks = fins = rsts = pshs = 0
        window_sizes = [0] * n
        tcp_hdr_lens = [0] * n
        tcp_lens = [0] * n

    # TTL
    ttls = [p[IP].ttl for p in ip_packets]

    # IP ID normalized
    ip_ids = [p[IP].id for p in ip_packets]
    max_ip_id = 65535
    avg_ip_id_norm = float(np.mean(ip_ids)) / max_ip_id if ip_ids else 0.5

    # DF flag
    df_flags = [1 if p[IP].flags.DF else 0 for p in ip_packets]
    df_ratio = float(np.mean(df_flags)) if df_flags else 0.5

    # Duration
    duration = max(timestamps) - min(timestamps) if n > 1 else 0.001
    duration = max(duration, 0.001)

    # Ports
    src_port = first[TCP].sport if is_tcp else (first[UDP].sport if is_udp else 0)
    dst_port = first[TCP].dport if is_tcp else (first[UDP].dport if is_udp else 0)

    def is_internal_ip(ip_str: str) -> int:
        parts = ip_str.split(".")
        if len(parts) != 4:
            return 0
        try:
            a, b = int(parts[0]), int(parts[1])
            if a == 10:
                return 1
            if a == 172 and 16 <= b <= 31:
                return 1
            if a == 192 and b == 168:
                return 1
        except ValueError:
            return 0
        return 0

    dst_ip = first[IP].dst
    return {
        "avg_packet_len": float(np.mean(sizes)),
        "std_packet_len": float(np.std(sizes)) if n > 1 else 0.0,
        "avg_ip_len": float(np.mean(sizes)),
        "std_ip_len": float(np.std(sizes)) if n > 1 else 0.0,
        "avg_tcp_len": float(np.mean(tcp_lens)),
        "std_tcp_len": float(np.std(tcp_lens)) if n > 1 else 0.0,
        "total_bytes": float(sum(sizes)),
        "avg_ttl": float(np.mean(ttls)),
        "ip_proto": float(ip_proto),
        "tcp_ratio": float(is_tcp),
        "udp_ratio": float(is_udp),
        "other_proto_ratio": float(0 if (is_tcp or is_udp) else 1),
        "avg_window_size": float(np.mean(window_sizes)) if window_sizes else 0.0,
        "std_window_size": float(np.std(window_sizes)) if len(window_sizes) > 1 else 0.0,
        "syn_count": syns,
        "ack_count": acks,
        "push_count": pshs,
        "fin_count": fins,
        "rst_count": rsts,
        "avg_hdr_len": float(np.mean(tcp_hdr_lens)) if tcp_hdr_lens else 0.0,
        "total_duration": duration,
        "avg_inter_arrival": float(np.mean(iats)) if iats else 0.0,
        "std_inter_arrival": float(np.std(iats)) if len(iats) > 1 else 0.0,
        "packet_rate": n / duration if duration > 0 else 0.0,
        "src_port_entropy": 0.0 if src_port == 0 else 1.0,
        "dst_port_entropy": 0.0 if dst_port == 0 else 1.0,
        "well_known_port_ratio": 1.0 if dst_port <= 1023 else 0.0,
        "high_port_ratio": 1.0 if dst_port > 1023 else 0.0,
        "unique_dst_ip_count": 1,
        "internal_ip_ratio": float(is_internal_ip(dst_ip)),
        "df_flag_ratio": df_ratio,
        "avg_ip_id": avg_ip_id_norm,
    }


def flows_from_pcap(path: Path):
    """Group packets by 5-tuple into flows and extract features."""
    try:
        packets = rdpcap(str(path))
    except Exception as e:
        print(f"  [WARN] Failed to read {path.name}: {e}")
        return []

    flows: dict[tuple, list] = {}
    for p in packets:
        if not p.haslayer(IP):
            continue
        ip = p[IP]
        proto = ip.proto
        if proto == 6 and ip.haslayer(TCP):
            tp = ip[TCP]
            key = (ip.src, tp.sport, ip.dst, tp.dport, proto)
        elif proto == 17 and ip.haslayer(UDP):
            tp = ip[UDP]
            key = (ip.src, tp.sport, ip.dst, tp.dport, proto)
        else:
            continue

        flows.setdefault(key, []).append(p)

    results = []
    for _key, pkts in list(flows.items())[:MAX_FLOWS_PER_FILE]:
        feat = extract_features_from_flow(pkts)
        if feat:
            results.append(feat)
    return results


def to_array(features: dict) -> np.ndarray:
    return np.array([features[name] for name in FEATURE_NAMES])


def main():
    benign_dir = DATASET_DIR / "Benign"
    malware_dir = DATASET_DIR / "Malware"

    all_X = []
    all_y = []

    # Collect benign features
    benign_files = list(benign_dir.glob("*.pcap"))
    print(f"Processing {len(benign_files)} benign pcap files...")
    for f in benign_files:
        print(f"  {f.name}...", end=" ", flush=True)
        feats = flows_from_pcap(f)
        for feat in feats:
            all_X.append(to_array(feat))
            all_y.append(0)
        print(f"{len(feats)} flows")

    # Collect malware features
    malware_files = list(malware_dir.glob("*.pcap"))
    print(f"Processing {len(malware_files)} malware pcap files...")
    for f in malware_files:
        print(f"  {f.name}...", end=" ", flush=True)
        feats = flows_from_pcap(f)
        for feat in feats:
            all_X.append(to_array(feat))
            all_y.append(1)
        print(f"{len(feats)} flows")

    X = np.array(all_X)
    y = np.array(all_y)
    print(f"\nDataset: {len(y)} samples ({np.sum(y == 0)} benign, {np.sum(y == 1)} malware)")
    print(f"Features: {X.shape[1]}")

    # Train scaler + SVM
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    model = LinearSVC(C=1.0, class_weight="balanced", max_iter=5000, dual=False)
    model.fit(X_scaled, y)

    # Cross-validate
    scores = cross_val_score(model, X_scaled, y, cv=5, scoring="accuracy")
    print(f"\nCross-validation accuracy: {scores.mean():.4f} (+/- {scores.std():.4f})")

    # Save
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "scaler": scaler}, OUTPUT_PATH)
    print(f"Saved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
