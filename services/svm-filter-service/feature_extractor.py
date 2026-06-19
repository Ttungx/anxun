"""
Unified 32-dimension feature extractor for traffic classification.

This module is the SINGLE source of truth for feature semantics. Both the
training pipeline (``train_svm.py``) and the online inference path
(``edge-agent/app/flow_processor.py``) MUST produce feature vectors with
identical semantics for each of the 32 dimensions.

Two extraction entry points are provided:

- :func:`extract_features_from_packet_text` — parse a TrafficLLM-style
  ``<packet>:`` text description (used by training datasets).
- :func:`extract_features_from_flow` — aggregate a list of raw packet
  dicts into the same 32-dim vector (used by edge-agent at inference time).

The 32 dimensions (indices 0-31):

    ===  Index  Name                    Source ===
    A   0      avg_packet_len           mean frame.len across packets
    A   1      std_packet_len           stddev of frame.len
    A   2      avg_ip_len               mean ip.len
    A   3      std_ip_len               stddev of ip.len
    A   4      avg_tcp_len              mean tcp.len (payload bytes)
    A   5      std_tcp_len              stddev of tcp.len
    A   6      total_bytes              sum of frame.len
    A   7      avg_ttl                  mean ip.ttl
    B   8      ip_proto                 protocol number (6=TCP, 17=UDP, …)
    B   9      tcp_ratio                fraction of TCP packets
    B   10     udp_ratio                fraction of UDP packets
    B   11     other_proto_ratio        fraction of non-TCP/UDP packets
    C   12     avg_window_size          mean tcp.window_size
    C   13     std_window_size          stddev of tcp.window_size
    C   14     syn_count                total SYN flags
    C   15     ack_count                total ACK flags
    C   16     push_count               total PSH flags
    C   17     fin_count                total FIN flags
    C   18     rst_count                total RST flags
    C   19     avg_hdr_len              mean tcp.hdr_len
    D   20     total_duration           flow duration in seconds
    D   21     avg_inter_arrival        mean inter-packet interval
    D   22     std_inter_arrival        stddev of inter-packet interval
    D   23     packet_rate              packets per second
    E   24     src_port_entropy         Shannon entropy of source port distribution
    E   25     dst_port_entropy         Shannon entropy of dest port distribution
    E   26     well_known_port_ratio    fraction of dest ports <= 1023
    E   27     high_port_ratio          fraction of dest ports > 49151
    F   28     unique_dst_ip_count      distinct destination IPs (1 for single flow)
    F   29     internal_ip_ratio        fraction of packets to RFC-1918 IPs
    F   30     df_flag_ratio            fraction of packets with DF flag set
    F   31     avg_ip_id                mean normalized ip.id (0..1)
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any, Sequence

import numpy as np

N_FEATURES = 32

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

# ── Label sets (binary: normal=0, anomaly=1) ──────────────────────────

NORMAL_LABELS = {
    "normal", "benign", "0",
    "irc", "bittorrent", "ftp", "facetime", "gmail", "mysql",
    "outlook", "smb", "skype", "weibo", "worldofwarcraft",
}

ANOMALY_LABELS = {
    "apt", "malicious", "1",
    "virut", "neris", "rbot",
    "cridex", "geodo", "htbot", "miuref", "nsis-ay",
    "shifu", "tinba", "zeus",
}


def label_to_binary(label: str) -> int | None:
    """Map a dataset label string to 0 (normal) / 1 (anomaly) / None (skip)."""
    clean = label.strip().lower()
    if clean in NORMAL_LABELS:
        return 0
    if clean in ANOMALY_LABELS:
        return 1
    return None


# ── Helpers ───────────────────────────────────────────────────────────

def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if isinstance(value, str):
            value = value.strip()
            if value.startswith("0x"):
                return float(int(value, 16))
            return float(value)
        return float(value)
    except (ValueError, TypeError):
        return default


def _is_internal_ip(ip: str) -> bool:
    if not ip:
        return False
    parts = ip.split(".")
    if len(parts) != 4:
        return False
    try:
        a, b = int(parts[0]), int(parts[1])
    except ValueError:
        return False
    return a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)


def _shannon_entropy(values: Sequence[int]) -> float:
    """Shannon entropy over a list of discrete values (e.g. port numbers)."""
    if not values:
        return 0.0
    counts = Counter(values)
    n = len(values)
    entropy = 0.0
    for count in counts.values():
        p = count / n
        if p > 0:
            entropy -= p * math.log2(p)
    return entropy


def _normalize_ip_id(ip_id: Any) -> float:
    value = _safe_float(ip_id, -1)
    if value < 0:
        return 0.0
    return min(value / 65535.0, 1.0)


# ── Packet-field parsing (from TrafficLLM text) ──────────────────────

# Matches "key: value" inside the <packet>: block, splitting on ", " but
# also handling values that contain colons (e.g. "ip.id: 0x0000449a").
_FIELD_PAIR_RE = re.compile(r"([\w.]+):\s*([^,]+)")


def _parse_packet_fields(instruction: str) -> dict[str, str] | None:
    """Extract key-value fields from a ``<packet>:`` text block.

    Returns ``None`` when the instruction has no ``<packet>:`` marker
    (e.g. CSIC HTTP-text format), so callers can skip those samples.
    """
    marker = "<packet>:"
    idx = instruction.find(marker)
    if idx == -1:
        return None
    packet_text = instruction[idx + len(marker):]
    fields: dict[str, str] = {}
    for key, value in _FIELD_PAIR_RE.findall(packet_text):
        fields[key.strip()] = value.strip()
    return fields


# ── Unified per-packet dict ────────────────────────────────────────────

def _packet_dict_from_fields(fields: dict[str, str]) -> dict[str, Any]:
    """Normalise parsed text fields into a canonical packet dict.

    This dict mirrors what :func:`_aggregate_packets` expects, so that the
    text-based (training) and pcap-based (inference) paths converge on the
    same aggregation logic.
    """
    ip_proto = _safe_float(fields.get("ip.proto", 0))
    is_tcp = ip_proto == 6
    is_udp = ip_proto == 17

    src_port = _safe_float(fields.get("tcp.srcport", fields.get("udp.srcport", 0)))
    dst_port = _safe_float(fields.get("tcp.dstport", fields.get("udp.dstport", 0)))

    # Prefer individual flag fields (present in TrafficLLM text), fall back
    # to parsing the raw ``tcp.flags`` bitmask only if those are missing.
    def _flag(name: str, mask: int) -> float:
        if name in fields:
            return _safe_float(fields[name])
        try:
            return float((int(flags_val) & mask) >> bin(mask).count("0") - 1) if flags_val else 0.0
        except (ValueError, TypeError):
            return 0.0

    flags_raw = fields.get("tcp.flags", "0x00000000")
    flags_val = int(_safe_float(flags_raw, 0))

    return {
        "frame_len": _safe_float(fields.get("frame.len", 0)),
        "ip_len": _safe_float(fields.get("ip.len", 0)),
        "tcp_len": _safe_float(fields.get("tcp.len", 0)),
        "ip_ttl": _safe_float(fields.get("ip.ttl", 64)),
        "ip_proto": ip_proto,
        "is_tcp": is_tcp,
        "is_udp": is_udp,
        "src_port": int(src_port),
        "dst_port": int(dst_port),
        "window_size": _safe_float(fields.get("tcp.window_size", 0)),
        "hdr_len": _safe_float(fields.get("tcp.hdr_len", 0)),
        "syn": _flag("tcp.flags.syn", 0x02),
        "ack": _flag("tcp.flags.ack", 0x10),
        "push": _flag("tcp.flags.push", 0x08),
        "fin": _flag("tcp.flags.fin", 0x01),
        "rst": _flag("tcp.flags.reset", 0x04),
        "df": _safe_float(fields.get("ip.flags.df", 0)),
        "ip_id": _normalize_ip_id(fields.get("ip.id", "0")),
        "dst_ip": fields.get("ip.dst", ""),
        "time_delta": _safe_float(fields.get("frame.time_delta", 0)),
    }


def _aggregate_packets(packets: list[dict[str, Any]]) -> np.ndarray:
    """Aggregate a list of canonical packet dicts into a 32-dim vector.

    This is the **single** aggregation function used by both training and
    inference paths.  All callers must normalise their raw data into the
    canonical dict shape before calling this.
    """
    n = len(packets)
    if n == 0:
        return np.zeros(N_FEATURES)

    frame_lens = [p["frame_len"] for p in packets]
    ip_lens = [p["ip_len"] for p in packets]
    tcp_lens = [p["tcp_len"] for p in packets]
    ttls = [p["ip_ttl"] for p in packets]
    windows = [p["window_size"] for p in packets]
    hdr_lens = [p["hdr_len"] for p in packets]
    src_ports = [p["src_port"] for p in packets]
    dst_ports = [p["dst_port"] for p in packets]
    df_flags = [p["df"] for p in packets]
    ip_ids = [p["ip_id"] for p in packets]
    dst_ips = [p["dst_ip"] for p in packets]

    syn = sum(p["syn"] for p in packets)
    ack = sum(p["ack"] for p in packets)
    push = sum(p["push"] for p in packets)
    fin = sum(p["fin"] for p in packets)
    rst = sum(p["rst"] for p in packets)

    tcp_count = sum(1 for p in packets if p["is_tcp"])
    udp_count = sum(1 for p in packets if p["is_udp"])

    # Time features
    time_deltas = [p["time_delta"] for p in packets if p["time_delta"] > 0]
    if time_deltas:
        total_duration = sum(time_deltas)
        avg_iat = float(np.mean(time_deltas))
        std_iat = float(np.std(time_deltas)) if len(time_deltas) > 1 else 0.0
    else:
        # Single-packet or no inter-arrival data — use conservative defaults
        total_duration = 0.001
        avg_iat = 0.0
        std_iat = 0.0
    packet_rate = n / total_duration if total_duration > 0 else 0.0

    # Port features
    src_entropy = _shannon_entropy([p for p in src_ports if p > 0])
    dst_entropy = _shannon_entropy([p for p in dst_ports if p > 0])
    well_known = sum(1 for p in dst_ports if 0 < p <= 1023)
    high_port = sum(1 for p in dst_ports if p > 49151)
    valid_dst = sum(1 for p in dst_ports if p > 0)

    # Address features
    unique_dst_ips = len(set(ip for ip in dst_ips if ip))
    internal_count = sum(1 for ip in dst_ips if _is_internal_ip(ip))

    features = np.zeros(N_FEATURES)
    features[0] = float(np.mean(frame_lens))
    features[1] = float(np.std(frame_lens)) if n > 1 else 0.0
    features[2] = float(np.mean(ip_lens))
    features[3] = float(np.std(ip_lens)) if n > 1 else 0.0
    features[4] = float(np.mean(tcp_lens)) if tcp_lens else 0.0
    features[5] = float(np.std(tcp_lens)) if len(tcp_lens) > 1 else 0.0
    features[6] = float(sum(frame_lens))
    features[7] = float(np.mean(ttls))
    features[8] = float(packets[0]["ip_proto"])  # protocol is per-flow
    features[9] = tcp_count / n
    features[10] = udp_count / n
    features[11] = (n - tcp_count - udp_count) / n
    features[12] = float(np.mean(windows)) if windows else 0.0
    features[13] = float(np.std(windows)) if len(windows) > 1 else 0.0
    features[14] = float(syn)
    features[15] = float(ack)
    features[16] = float(push)
    features[17] = float(fin)
    features[18] = float(rst)
    features[19] = float(np.mean(hdr_lens)) if hdr_lens else 0.0
    features[20] = float(total_duration)
    features[21] = avg_iat
    features[22] = std_iat
    features[23] = float(packet_rate)
    features[24] = float(src_entropy)
    features[25] = float(dst_entropy)
    features[26] = well_known / valid_dst if valid_dst > 0 else 0.0
    features[27] = high_port / valid_dst if valid_dst > 0 else 0.0
    features[28] = float(unique_dst_ips if unique_dst_ips > 0 else 1)
    features[29] = internal_count / n if n > 0 else 0.0
    features[30] = float(np.mean(df_flags)) if df_flags else 0.0
    features[31] = float(np.mean(ip_ids)) if ip_ids else 0.0

    # Clean up NaN / inf
    features = np.nan_to_num(features, nan=0.0, posinf=0.0, neginf=0.0)
    return features


# ── Public API ─────────────────────────────────────────────────────────

def extract_features_from_packet_text(instruction: str) -> np.ndarray | None:
    """Extract a 32-dim feature vector from a TrafficLLM ``<packet>:`` text.

    Returns ``None`` if the instruction has no parseable packet block
    (e.g. CSIC HTTP-text format).
    """
    fields = _parse_packet_fields(instruction)
    if fields is None:
        return None
    packet = _packet_dict_from_fields(fields)
    return _aggregate_packets([packet])


def extract_features_from_flow(packets: list[dict[str, Any]]) -> np.ndarray:
    """Extract a 32-dim feature vector from a list of canonical packet dicts.

    Used by edge-agent at inference time. Each dict must have the same keys
    produced by :func:`_packet_dict_from_fields`.
    """
    return _aggregate_packets(packets)


def features_to_dict(vec: np.ndarray) -> dict[str, float]:
    """Convert a 32-dim vector to a named dict (for API payloads)."""
    return {name: float(vec[i]) for i, name in enumerate(FEATURE_NAMES)}
