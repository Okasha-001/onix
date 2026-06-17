"""
ONIX — PCAP Layout Structure Parser
===================================
Forensically parses Wireshark packet capture (.pcap) files locally in binary mode.
Isolates sender/receiver IP addresses, TCP/UDP port parameters, and protocols.
"""
import struct
import os
import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

class PCAPLayoutParser:
    """Parses raw Wireshark PCAP packets to build local network intelligence."""

    @staticmethod
    def parse_pcap(filepath: str) -> List[Dict[str, Any]]:
        """
        Parses the binary layouts of a standard PCAP file.
        
        Returns:
            List of dictionaries documenting extracted network packet parameters.
        """
        connections = []
        if not filepath or not os.path.exists(filepath):
            return connections

        try:
            file_size = os.path.getsize(filepath)
            with open(filepath, "rb") as f:
                header = f.read(24)
                if len(header) < 24:
                    return connections
                    
                magic = struct.unpack("<I", header[0:4])[0]
                if magic == 0x0A0D0D0A:
                    return PCAPLayoutParser._parse_pcapng(f, file_size)
                if magic not in [0xa1b2c3d4, 0xd4c3b2a1]:
                    logger.warning("Invalid PCAP magic bytes: %s", header[0:4].hex())
                    return []

                offset = 24
                while offset < file_size:
                    pkt_header = f.read(16)
                    if len(pkt_header) < 16:
                        break
                        
                    # Packet lengths (orig_len, incl_len)
                    incl_len = struct.unpack("<I", pkt_header[8:12])[0]
                    pkt_data = f.read(incl_len)
                    
                    if len(pkt_data) >= 34: # Ethernet (14) + IPv4 (20) minimal length
                        # Parse IPv4 Header
                        proto = pkt_data[23]
                        s_ip = ".".join(str(b) for b in pkt_data[26:30])
                        d_ip = ".".join(str(b) for b in pkt_data[30:34])
                        
                        protocol_name = "Other"
                        s_port = 0
                        d_port = 0
                        
                        if proto == 6: # TCP
                            protocol_name = "TCP"
                            if len(pkt_data) >= 38:
                                s_port = struct.unpack(">H", pkt_data[34:36])[0]
                                d_port = struct.unpack(">H", pkt_data[36:38])[0]
                        elif proto == 17: # UDP
                            protocol_name = "UDP"
                            if len(pkt_data) >= 38:
                                s_port = struct.unpack(">H", pkt_data[34:36])[0]
                                d_port = struct.unpack(">H", pkt_data[36:38])[0]

                        connections.append({
                            "source_ip": s_ip,
                            "dest_ip": d_ip,
                            "protocol": protocol_name,
                            "source_port": s_port,
                            "dest_port": d_port,
                            "length": incl_len
                        })
                        
                    offset += 16 + incl_len
                    # Limit to prevent CPU locking on huge files
                    if len(connections) >= 50:
                        break

        except Exception as e:
            logger.error("PCAP structural parsing error: %s", e)

        return connections

    @staticmethod
    def _parse_pcapng(f, file_size: int) -> List[Dict[str, Any]]:
        """Parse PCAPNG enhanced packet blocks (EPB, type 6)."""
        connections: List[Dict[str, Any]] = []
        try:
            f.seek(0)
            while f.tell() < file_size and len(connections) < 50:
                block_header = f.read(8)
                if len(block_header) < 8:
                    break
                block_type, block_len = struct.unpack("<II", block_header)
                if block_len < 12:
                    break
                body_len = block_len - 12
                body = f.read(body_len)
                f.read(4)

                if block_type != 6 or len(body) < 20:
                    continue

                captured_len = struct.unpack("<I", body[12:16])[0]
                pkt_data = body[20:20 + captured_len]
                conn = PCAPLayoutParser._extract_ipv4_connection(pkt_data, captured_len)
                if conn:
                    connections.append(conn)
        except Exception as exc:
            logger.error("PCAPNG parsing error: %s", exc)
        return connections

    @staticmethod
    def _extract_ipv4_connection(pkt_data: bytes, incl_len: int) -> Dict[str, Any] | None:
        if len(pkt_data) < 34:
            return None
        proto = pkt_data[23]
        s_ip = ".".join(str(b) for b in pkt_data[26:30])
        d_ip = ".".join(str(b) for b in pkt_data[30:34])
        protocol_name = "Other"
        s_port = 0
        d_port = 0
        if proto == 6 and len(pkt_data) >= 38:
            protocol_name = "TCP"
            s_port = struct.unpack(">H", pkt_data[34:36])[0]
            d_port = struct.unpack(">H", pkt_data[36:38])[0]
        elif proto == 17 and len(pkt_data) >= 38:
            protocol_name = "UDP"
            s_port = struct.unpack(">H", pkt_data[34:36])[0]
            d_port = struct.unpack(">H", pkt_data[36:38])[0]
        return {
            "source_ip": s_ip,
            "dest_ip": d_ip,
            "protocol": protocol_name,
            "source_port": s_port,
            "dest_port": d_port,
            "length": incl_len,
        }
