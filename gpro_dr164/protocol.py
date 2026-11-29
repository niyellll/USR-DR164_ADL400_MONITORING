"""Strict, read-only Modbus TCP client for USR-DR164 protocol-conversion mode.

Only function 0x03 (read holding registers) is implemented intentionally.
The gateway must be configured as Socket A TCP Server + Protocol Conversion.
"""
from __future__ import annotations

import socket
import struct


class ModbusError(Exception):
    """Reject corrupt, mismatched, truncated or exceptional Modbus replies."""


class ModbusTCP:
    def __init__(self, host: str, port: int, timeout: float = 3.0):
        if not host or not 1 <= int(port) <= 65535:
            raise ValueError("Host dan port gateway tidak valid")
        if not 0.2 <= float(timeout) <= 30:
            raise ValueError("Timeout harus 0.2..30 detik")
        self.socket = socket.create_connection((host, int(port)), timeout=float(timeout))
        self.socket.settimeout(float(timeout))
        self.transaction_id = 0

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.socket.close()

    def _read_exact(self, size: int) -> bytes:
        result = bytearray()
        while len(result) < size:
            try:
                chunk = self.socket.recv(size - len(result))
            except (socket.timeout, OSError) as exc:
                raise ModbusError(f"Timeout/koneksi saat menerima paket: {exc}") from exc
            if not chunk:
                raise ModbusError("Koneksi tertutup; respons Modbus terpotong")
            result.extend(chunk)
        return bytes(result)

    def read_holding(self, slave: int, address: int, count: int) -> list[int]:
        """Use FC03 only. Do not implement any Modbus write function."""
        if isinstance(slave, bool) or not isinstance(slave, int) or not 1 <= slave <= 247:
            raise ValueError("Slave ID harus integer 1..247")
        if isinstance(address, bool) or not isinstance(address, int) or not 0 <= address <= 65535:
            raise ValueError("Alamat register tidak valid")
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 125:
            raise ValueError("Jumlah register harus integer 1..125")
        if address + count > 65536:
            raise ValueError("Rentang alamat melampaui register Modbus")
        self.transaction_id = (self.transaction_id + 1) % 65536
        request = struct.pack(">HHHBBHH", self.transaction_id, 0, 6, slave, 3, address, count)
        try:
            self.socket.sendall(request)
        except OSError as exc:
            raise ModbusError(f"Gagal mengirim permintaan: {exc}") from exc

        header = self._read_exact(7)
        reply_tid, protocol_id, length, unit_id = struct.unpack(">HHHB", header)
        if reply_tid != self.transaction_id:
            raise ModbusError(f"Transaction ID salah: {reply_tid} != {self.transaction_id}")
        if protocol_id != 0:
            raise ModbusError(f"Protocol ID salah: {protocol_id}")
        if unit_id != slave:
            raise ModbusError(f"Slave ID salah: {unit_id} != {slave}")
        if not 3 <= length <= 253:
            raise ModbusError(f"MBAP length salah: {length}")
        pdu = self._read_exact(length - 1)
        function = pdu[0]
        if function == 0x83:
            if len(pdu) != 2:
                raise ModbusError("Panjang exception response tidak valid")
            raise ModbusError(f"Modbus exception code {pdu[1]}")
        if function != 0x03:
            raise ModbusError(f"Function code tidak cocok: 0x{function:02X}")
        wanted_bytes = 2 * count
        if len(pdu) != 2 + wanted_bytes or pdu[1] != wanted_bytes:
            raise ModbusError(f"Jumlah byte respons salah; diharapkan {wanted_bytes}")
        return list(struct.unpack(">" + "H" * count, pdu[2:]))
