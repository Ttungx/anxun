"""
探微 (Tanwei) - 流重组与特征提取模块
负责五元组流重组、双重截断、统计特征提取
"""

import os
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import binascii
import hashlib

import numpy as np
from scapy.all import IP, TCP, UDP
from loguru import logger

from tanwei_traffic import (
    FlowHeaderV2,
    FlowObservationV2,
    PacketObservationV2,
    build_bidirectional_flow_identity,
    validate_observation,
)

from .logging_config import setup_logger

logger = setup_logger("edge-agent")


@dataclass
class FiveTuple:
    """五元组数据结构"""
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: str

    def to_dict(self) -> dict:
        return {
            "src_ip": self.src_ip,
            "dst_ip": self.dst_ip,
            "src_port": self.src_port,
            "dst_port": self.dst_port,
            "protocol": self.protocol
        }

    def __hash__(self):
        return hash((self.src_ip, self.dst_ip, self.src_port, self.dst_port, self.protocol))

    def __eq__(self, other):
        if not isinstance(other, FiveTuple):
            return False
        return (
            self.src_ip == other.src_ip and
            self.dst_ip == other.dst_ip and
            self.src_port == other.src_port and
            self.dst_port == other.dst_port and
            self.protocol == other.protocol
        )


@dataclass
class PacketInfo:
    """数据包信息"""
    timestamp: float
    size: int
    tcp_flags: int = 0
    payload: bytes = b""
    raw_data: bytes = b""
    direction: str = "unknown"
    ip_length: int | None = None
    transport_payload_length: int | None = None
    tcp_window: int | None = None
    transport_header_length: int | None = None
    udp_length: int | None = None
    missing_fields: tuple[str, ...] = ()

    # TCP 标志位解析
    @property
    def flag_syn(self) -> int:
        return (self.tcp_flags & 0x02) >> 1

    @property
    def flag_ack(self) -> int:
        return (self.tcp_flags & 0x10) >> 4

    @property
    def flag_fin(self) -> int:
        return self.tcp_flags & 0x01

    @property
    def flag_rst(self) -> int:
        return (self.tcp_flags & 0x04) >> 2

    @property
    def flag_psh(self) -> int:
        return (self.tcp_flags & 0x08) >> 3


@dataclass
class Flow:
    """双向会话流"""
    five_tuple: FiveTuple
    packets: List[PacketInfo] = field(default_factory=list)
    start_time: float = 0.0
    end_time: float = 0.0
    originator_endpoint: tuple[str, int] | None = None
    truncated: bool = False
    truncation_reason: str | None = None

    def add_packet(self, packet: PacketInfo):
        """添加数据包到流"""
        if not self.packets:
            self.start_time = packet.timestamp
        self.packets.append(packet)
        self.end_time = packet.timestamp

    @property
    def duration(self) -> float:
        """流持续时间（秒）"""
        if not self.packets:
            return 0.0
        return self.end_time - self.start_time

    @property
    def total_bytes(self) -> int:
        """总字节数"""
        return sum(p.size for p in self.packets)

    @property
    def packet_count(self) -> int:
        """数据包数量"""
        return len(self.packets)


class FlowProcessor:
    """流处理器：五元组重组 + 双重截断 + 特征提取"""

    # 配置参数
    MAX_TIME_WINDOW = 60  # 时间窗口最大值（秒）
    MAX_PACKET_COUNT = 10  # 最大包数量
    MAX_PACKET_LENGTH = 256  # 单包最大长度（字节）

    def __init__(self, max_time_window: int = 60, max_packet_count: int = 10):
        self.max_time_window = max_time_window
        self.max_packet_count = max_packet_count
        logger.info(f"FlowProcessor initialized: time_window={max_time_window}s, max_packets={max_packet_count}")

    def _get_five_tuple(self, packet) -> Optional[FiveTuple]:
        """从数据包提取五元组"""
        if not packet.haslayer(IP):
            return None

        ip_layer = packet[IP]
        src_ip = ip_layer.src
        dst_ip = ip_layer.dst
        protocol = "Unknown"
        src_port = 0
        dst_port = 0

        if packet.haslayer(TCP):
            protocol = "TCP"
            tcp_layer = packet[TCP]
            src_port = tcp_layer.sport
            dst_port = tcp_layer.dport
        elif packet.haslayer(UDP):
            protocol = "UDP"
            udp_layer = packet[UDP]
            src_port = udp_layer.sport
            dst_port = udp_layer.dport
        else:
            protocol_num = ip_layer.proto
            protocol = f"IP_{protocol_num}"

        return FiveTuple(
            src_ip=src_ip,
            dst_ip=dst_ip,
            src_port=src_port,
            dst_port=dst_port,
            protocol=protocol
        )

    def _get_packet_info(self, packet) -> Optional[PacketInfo]:
        """从数据包提取信息"""
        try:
            timestamp = float(packet.time)
            size = len(packet)
            tcp_flags = 0
            payload = b""
            ip_length = int(packet[IP].len) if packet.haslayer(IP) and packet[IP].len is not None else None
            transport_payload_length = None
            tcp_window = None
            transport_header_length = None
            udp_length = None

            if packet.haslayer(TCP):
                tcp_flags = int(packet[TCP].flags)
                payload = bytes(packet[TCP].payload)
                transport_payload_length = len(payload)
                tcp_window = int(packet[TCP].window)
                if packet[TCP].dataofs is not None:
                    transport_header_length = int(packet[TCP].dataofs) * 4
            elif packet.haslayer(UDP):
                payload = bytes(packet[UDP].payload)
                transport_payload_length = len(payload)
                udp_length = int(packet[UDP].len) if packet[UDP].len is not None else None

            raw_data = bytes(packet)
            missing_fields = tuple(
                name
                for name, value in (
                    ("ip_length", ip_length),
                    ("transport_payload_length", transport_payload_length),
                    ("tcp_window", tcp_window if packet.haslayer(TCP) else 0),
                    ("transport_header_length", transport_header_length if packet.haslayer(TCP) else 0),
                    ("udp_length", udp_length if packet.haslayer(UDP) else 0),
                )
                if value is None
            )

            return PacketInfo(
                timestamp=timestamp,
                size=size,
                tcp_flags=tcp_flags,
                payload=payload,
                raw_data=raw_data,
                ip_length=ip_length,
                transport_payload_length=transport_payload_length,
                tcp_window=tcp_window,
                transport_header_length=transport_header_length,
                udp_length=udp_length,
                missing_fields=missing_fields,
            )
        except Exception as e:
            logger.warning(f"Failed to extract packet info: {e}")
            return None

    def _normalize_five_tuple(self, five_tuple: FiveTuple) -> FiveTuple:
        """
        标准化五元组，确保双向流归并到同一会话
        规则：将较小的 IP:Port 组合放在前面
        """
        endpoint1 = (five_tuple.src_ip, five_tuple.src_port)
        endpoint2 = (five_tuple.dst_ip, five_tuple.dst_port)

        if endpoint1 > endpoint2:
            return FiveTuple(
                src_ip=five_tuple.dst_ip,
                dst_ip=five_tuple.src_ip,
                src_port=five_tuple.dst_port,
                dst_port=five_tuple.src_port,
                protocol=five_tuple.protocol
            )
        return five_tuple

    def extract_flows(self, pcap_path: str) -> List[Flow]:
        """
        阶段1：基于五元组的流重组（流式读取，防 OOM）

        Args:
            pcap_path: Pcap 文件路径

        Returns:
            流列表
        """
        from scapy.all import PcapReader
        logger.info(f"Extracting flows from: {pcap_path} in stream mode")

        # 流重组字典
        flows_dict: Dict[FiveTuple, Flow] = {}
        packet_count = 0

        try:
            with PcapReader(pcap_path) as pcap_reader:
                for packet in pcap_reader:
                    packet_count += 1
                    five_tuple = self._get_five_tuple(packet)
                    if five_tuple is None:
                        continue

                    packet_info = self._get_packet_info(packet)
                    if packet_info is None:
                        continue

                    # 标准化五元组以合并双向流
                    normalized_tuple = self._normalize_five_tuple(five_tuple)

                    if normalized_tuple not in flows_dict:
                        flows_dict[normalized_tuple] = Flow(
                            five_tuple=normalized_tuple,
                            originator_endpoint=(five_tuple.src_ip, five_tuple.src_port),
                        )

                    flow = flows_dict[normalized_tuple]
                    packet_info.direction = (
                        "o2r"
                        if (five_tuple.src_ip, five_tuple.src_port) == flow.originator_endpoint
                        else "r2o"
                    )
                    
                    # 物理截断防线：包数达标或时间超窗口直接跳过记录
                    if flow.packet_count >= self.max_packet_count:
                        flow.truncated = True
                        flow.truncation_reason = "max_packet_count"
                        continue
                    if flow.packet_count > 0 and (packet_info.timestamp - flow.start_time) > self.max_time_window:
                        flow.truncated = True
                        flow.truncation_reason = "max_time_window"
                        continue
                        
                    flow.add_packet(packet_info)
        except Exception as e:
            logger.error(f"Failed to read pcap file: {e}")
            return []

        flows = list(flows_dict.values())
        logger.info(f"Extracted {len(flows)} flows from {packet_count} packets")

        return flows

    def truncate_flow(self, flow: Flow) -> Flow:
        """
        阶段2：双重特征截断
        - 时间窗口 <= max_time_window 秒
        - 提取包数量 <= max_packet_count 个
        """
        truncated_packets = []
        start_time = None

        for packet in flow.packets:
            # 初始化起始时间
            if start_time is None:
                start_time = packet.timestamp
                truncated_packets.append(packet)
                continue

            # 时间窗口检查
            time_elapsed = packet.timestamp - start_time
            if time_elapsed > self.max_time_window:
                break

            # 包数量检查
            if len(truncated_packets) >= self.max_packet_count:
                break

            truncated_packets.append(packet)

        # 创建截断后的流
        truncated_flow = Flow(
            five_tuple=flow.five_tuple,
            packets=truncated_packets,
            start_time=truncated_packets[0].timestamp if truncated_packets else 0.0,
            end_time=truncated_packets[-1].timestamp if truncated_packets else 0.0,
            originator_endpoint=flow.originator_endpoint,
            truncated=flow.truncated or len(truncated_packets) < len(flow.packets),
            truncation_reason=(
                flow.truncation_reason
                or ("max_packet_count_or_time_window" if len(truncated_packets) < len(flow.packets) else None)
            ),
        )

        return truncated_flow

    @staticmethod
    def _tcp_flags_text(value: int) -> str:
        names = ((0x02, "S"), (0x10, "A"), (0x08, "P"), (0x01, "F"), (0x04, "R"), (0x20, "U"))
        return "".join(name for mask, name in names if value & mask) or "-"

    def to_canonical_observation(
        self,
        flow: Flow,
        *,
        task_id: str,
        source_dataset: str,
        source_label: str,
        label_provenance: str,
        capture_identity_kind: str = "unavailable",
        capture_identity: str | None = None,
    ) -> FlowObservationV2:
        """Materialize the shared observation without changing the legacy classifier path."""

        flow_identity = build_bidirectional_flow_identity(
            source_dataset=source_dataset,
            capture_identity=capture_identity,
            l4_protocol=flow.five_tuple.protocol,
            endpoint_a_address=flow.five_tuple.src_ip,
            endpoint_a_port=flow.five_tuple.src_port,
            endpoint_b_address=flow.five_tuple.dst_ip,
            endpoint_b_port=flow.five_tuple.dst_port,
        )
        sample_id = hashlib.sha256(f"{task_id}:{flow_identity}".encode("utf-8")).hexdigest()
        packets = []
        previous_timestamp = None
        for index, packet in enumerate(flow.packets):
            delta_us = 0 if previous_timestamp is None else max(0, round((packet.timestamp - previous_timestamp) * 1_000_000))
            previous_timestamp = packet.timestamp
            packets.append(
                PacketObservationV2(
                    index=index,
                    direction=packet.direction if packet.direction in {"o2r", "r2o"} else "unknown",
                    frame_length=packet.size,
                    ip_length=packet.ip_length,
                    transport_payload_length=packet.transport_payload_length,
                    delta_us=delta_us,
                    tcp_flags=self._tcp_flags_text(packet.tcp_flags) if flow.five_tuple.protocol.upper() == "TCP" else None,
                    tcp_window=packet.tcp_window,
                    transport_header_length=packet.transport_header_length,
                    udp_length=packet.udp_length,
                    missing_fields=packet.missing_fields,
                )
            )
        observation = FlowObservationV2(
            sample_id=sample_id,
            task_id=task_id,
            source_dataset=source_dataset,
            source_label=source_label,
            label_provenance=label_provenance,
            capture_identity_kind=capture_identity_kind,
            capture_identity=capture_identity,
            flow_identity=flow_identity,
            flow_header=FlowHeaderV2(
                l4_protocol=flow.five_tuple.protocol,
                originator_role="first_observed" if flow.originator_endpoint else "unknown",
                packet_count=len(packets),
                total_bytes=flow.total_bytes,
                duration_us=round(flow.duration * 1_000_000) if packets else None,
                truncated=flow.truncated,
                truncation_reason=flow.truncation_reason,
            ),
            packets=tuple(packets),
        )
        validate_observation(observation)
        return observation

    def extract_statistical_features(self, flow: Flow) -> dict:
        """提取 32 维统计特征用于 SVM 分类。"""
        if not flow.packets:
            return {}

        n = len(flow.packets)
        packet_sizes = [p.size for p in flow.packets]
        inter_arrival_times = []

        for i in range(1, len(flow.packets)):
            iat = flow.packets[i].timestamp - flow.packets[i-1].timestamp
            inter_arrival_times.append(iat)

        flag_syn = sum(p.flag_syn for p in flow.packets)
        flag_ack = sum(p.flag_ack for p in flow.packets)
        flag_fin = sum(p.flag_fin for p in flow.packets)
        flag_rst = sum(p.flag_rst for p in flow.packets)
        flag_psh = sum(p.flag_psh for p in flow.packets)

        protocol = flow.five_tuple.protocol
        is_tcp = 1 if protocol == "TCP" else 0
        is_udp = 1 if protocol == "UDP" else 0
        ip_proto = 6 if is_tcp else (17 if is_udp else 0)

        ip_ttls = []
        tcp_hdr_lens = []
        window_sizes = []
        tcp_lens = []
        df_flags = []
        ip_ids = []

        for p in flow.packets:
            raw = p.raw_data
            # Find IP header start: skip Ethernet (14 bytes) or raw IP (0 bytes)
            ip_off = 0
            if len(raw) >= 14 and (raw[14] & 0xF0) == 0x40:
                ip_off = 14
            if len(raw) >= ip_off + 20 and (raw[ip_off] & 0xF0) == 0x40:
                ip_hdr = raw[ip_off:]
                ihl = (ip_hdr[0] & 0x0F) * 4
                ip_id = (ip_hdr[4] << 8) | ip_hdr[5]
                df = 1 if (ip_hdr[6] & 0x40) else 0
                ttl = ip_hdr[8]
                ip_ttls.append(ttl)
                df_flags.append(df)
                ip_ids.append(ip_id)

                if is_tcp and len(ip_hdr) >= ihl + 20:
                    tcp_hdr = ip_hdr[ihl:]
                    dataofs = ((tcp_hdr[12] >> 4) & 0xF) * 4
                    tcp_hdr_lens.append(dataofs)
                    win = (tcp_hdr[14] << 8) | tcp_hdr[15]
                    window_sizes.append(win)
                    tcp_payload_len = len(ip_hdr) - ihl - dataofs
                    tcp_lens.append(max(tcp_payload_len, 0))
                elif is_udp and len(ip_hdr) >= ihl + 8:
                    udp_hdr = ip_hdr[ihl:]
                    udp_len = (udp_hdr[4] << 8) | udp_hdr[5]
                    tcp_lens.append(max(udp_len - 8, 0))
                    tcp_hdr_lens.append(0)
                    window_sizes.append(0)
                else:
                    tcp_hdr_lens.append(0)
                    window_sizes.append(0)
                    tcp_lens.append(len(ip_hdr) - ihl)
            else:
                ip_ttls.append(64)
                df_flags.append(0)
                ip_ids.append(0)
                tcp_hdr_lens.append(0)
                window_sizes.append(0)
                tcp_lens.append(0)

        if not ip_ttls:
            ip_ttls = [64] * n
        if not df_flags:
            df_flags = [0] * n
        if not ip_ids:
            ip_ids = [0] * n

        flow_duration = flow.duration if flow.duration > 0 else 0.001

        dst_port = flow.five_tuple.dst_port
        src_port = flow.five_tuple.src_port

        def is_internal_ip(ip: str) -> int:
            if not ip:
                return 0
            parts = ip.split('.')
            if len(parts) != 4:
                return 0
            try:
                first = int(parts[0])
                second = int(parts[1])
                if first == 10:
                    return 1
                if first == 172 and 16 <= second <= 31:
                    return 1
                if first == 192 and second == 168:
                    return 1
            except ValueError:
                return 0
            return 0

        avg_ip_id_norm = float(np.mean(ip_ids)) / 65535 if ip_ids else 0.5

        features = {
            "avg_packet_len": float(np.mean(packet_sizes)) if packet_sizes else 0.0,
            "std_packet_len": float(np.std(packet_sizes)) if n > 1 else 0.0,
            "avg_ip_len": float(np.mean(packet_sizes)) if packet_sizes else 0.0,
            "std_ip_len": float(np.std(packet_sizes)) if n > 1 else 0.0,
            "avg_tcp_len": float(np.mean(tcp_lens)) if tcp_lens else 0.0,
            "std_tcp_len": float(np.std(tcp_lens)) if n > 1 else 0.0,
            "total_bytes": float(flow.total_bytes),
            "avg_ttl": float(np.mean(ip_ttls)),
            "ip_proto": float(ip_proto),
            "tcp_ratio": float(is_tcp),
            "udp_ratio": float(is_udp),
            "other_proto_ratio": float(0 if (is_tcp or is_udp) else 1),
            "avg_window_size": float(np.mean(window_sizes)) if window_sizes else 0.0,
            "std_window_size": float(np.std(window_sizes)) if n > 1 else 0.0,
            "syn_count": flag_syn,
            "ack_count": flag_ack,
            "push_count": flag_psh,
            "fin_count": flag_fin,
            "rst_count": flag_rst,
            "avg_hdr_len": float(np.mean(tcp_hdr_lens)) if tcp_hdr_lens else 0.0,
            "total_duration": flow_duration,
            "avg_inter_arrival": float(np.mean(inter_arrival_times)) if inter_arrival_times else 0.0,
            "std_inter_arrival": float(np.std(inter_arrival_times)) if len(inter_arrival_times) > 1 else 0.0,
            "packet_rate": n / flow_duration if flow_duration > 0 else 0.0,
            "src_port_entropy": 0.0 if src_port == 0 else 1.0,
            "dst_port_entropy": 0.0 if dst_port == 0 else 1.0,
            "well_known_port_ratio": 1.0 if dst_port <= 1023 else 0.0,
            "high_port_ratio": 1.0 if dst_port > 1023 else 0.0,
            "unique_dst_ip_count": 1,
            "internal_ip_ratio": float(is_internal_ip(flow.five_tuple.dst_ip)),
            "df_flag_ratio": float(np.mean(df_flags)),
            "avg_ip_id": avg_ip_id_norm,
        }

        return features

    def extract_unified_features(self, flow: Flow) -> dict:
        """提取与训练侧语义一致的 32 维单包特征（统一真源）。

        关键：SVM 模型是用 TrafficLLM 单包文本（每行一个 ``<packet>:``）训练
        的——训练数据中每条样本是一个包的字段描述，提取为单包 32 维特征。
        因此推理时也必须用**单包**特征，而不是流级聚合（mean/std/entropy
        等统计量），否则特征分布完全不同，模型泛化失败。

        本方法取 flow 的第一个包，构造 canonical packet dict，调用
        ``extract_features_from_flow([single_packet])``（与训练用的
        ``extract_features_from_packet_text`` 走同一聚合函数），产出模型
        能识别的 32 维特征。

        废弃的多包聚合方法为 ``extract_statistical_features``（保留不删）。
        """
        from .feature_extractor import extract_features_from_flow, features_to_dict

        if not flow.packets:
            return {}

        # Take the first packet only — matches single-packet training distribution.
        p = flow.packets[0]
        protocol = flow.five_tuple.protocol
        is_tcp = protocol == "TCP"
        is_udp = protocol == "UDP"
        ip_proto = 6 if is_tcp else (17 if is_udp else 0)
        src_port = flow.five_tuple.src_port
        dst_port = flow.five_tuple.dst_port

        raw = p.raw_data
        ip_off = 0
        if len(raw) >= 14 and (raw[14] & 0xF0) == 0x40:
            ip_off = 14

        frame_len = float(p.size)
        ip_len = frame_len
        ip_ttl = 64.0
        ip_id_norm = 0.0
        df = 0.0
        tcp_len = 0.0
        hdr_len = 0.0
        window_size = 0.0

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

        vec = extract_features_from_flow([{
            "frame_len": frame_len,
            "ip_len": ip_len,
            "tcp_len": tcp_len,
            "ip_ttl": ip_ttl,
            "ip_proto": float(ip_proto),
            "is_tcp": float(is_tcp),
            "is_udp": float(is_udp),
            "src_port": int(src_port),
            "dst_port": int(dst_port),
            "window_size": window_size,
            "hdr_len": hdr_len,
            "syn": float(p.flag_syn),
            "ack": float(p.flag_ack),
            "push": float(p.flag_psh),
            "fin": float(p.flag_fin),
            "rst": float(p.flag_rst),
            "df": df,
            "ip_id": ip_id_norm,
            "dst_ip": flow.five_tuple.dst_ip,
            "time_delta": 0.0,
        }])
        return features_to_dict(vec)

    def flow_to_text(self, flow: Flow) -> str:
        """
        按照 TrafficLLM 可理解的领域规范格式进行跨模态指代文本拼接。
        """
        text_packets = []
        for packet in flow.packets[:self.max_packet_count]:
            packet_len = packet.size
            proto_val = flow.five_tuple.protocol
            src_port = flow.five_tuple.src_port
            dst_port = flow.five_tuple.dst_port
            # 将各维度硬编码为键值对纯文本
            text_desc = f"ip.len: {packet_len}, ip.proto: {proto_val}, tcp.srcport: {src_port}, tcp.dstport: {dst_port}, flags: {packet.tcp_flags}"
            text_packets.append(text_desc)
            
        return " | ".join(text_packets)

    def process_pcap(self, pcap_path: str) -> Tuple[List[Flow], dict]:
        """
        完整处理 Pcap 文件

        Returns:
            (截断后的流列表, 统计信息)
        """
        start_time = time.time()

        # 阶段1：流重组
        flows = self.extract_flows(pcap_path)

        # 阶段2：双重截断
        truncated_flows = [self.truncate_flow(flow) for flow in flows]

        # 统计信息
        stats = {
            "total_packets": sum(f.packet_count for f in flows),
            "total_flows": len(flows),
            "processing_time_ms": (time.time() - start_time) * 1000
        }

        logger.info(f"Pcap processing completed: {stats}")

        return truncated_flows, stats
