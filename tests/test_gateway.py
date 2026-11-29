import struct
import unittest
from unittest.mock import patch

from gpro_dr164.protocol import ModbusTCP, ModbusError
from gpro_dr164.registers import read_profile


def mbap(pdu, tid=1, unit=39, protocol=0):
    return struct.pack('>HHHB', tid, protocol, len(pdu)+1, unit) + pdu


class SocketFake:
    def __init__(self, response):
        self.buf = response
        self.requests = []
        self.closed = False

    def settimeout(self, x):
        pass

    def sendall(self, data):
        self.requests.append(data)

    def recv(self, n):
        chunk, self.buf = self.buf[:min(2,n)], self.buf[min(2,n):]
        return chunk

    def close(self):
        self.closed = True


class ProtocolTests(unittest.TestCase):
    def get_regs(self, payload, slave=39, count=2):
        sock = SocketFake(payload)
        with patch('gpro_dr164.protocol.socket.create_connection', return_value=sock):
            with ModbusTCP('127.0.0.1', 8899) as client:
                result = client.read_holding(slave, 0, count)
        return result, sock

    def test_valid_fragmented_reply(self):
        result, sock = self.get_regs(mbap(b'\x03\x04\x00\x00\x13\x88'))
        self.assertEqual(result, [0, 5000])
        self.assertEqual(sock.requests[0], struct.pack('>HHHBBHH', 1,0,6,39,3,0,2))
        self.assertTrue(sock.closed)

    def test_wrong_transaction(self):
        with self.assertRaisesRegex(ModbusError, 'Transaction ID'):
            self.get_regs(mbap(b'\x03\x04\x00\x00\x13\x88', tid=2))

    def test_wrong_slave(self):
        with self.assertRaisesRegex(ModbusError, 'Slave ID'):
            self.get_regs(mbap(b'\x03\x04\x00\x00\x13\x88', unit=31))

    def test_wrong_protocol(self):
        with self.assertRaisesRegex(ModbusError, 'Protocol ID'):
            self.get_regs(mbap(b'\x03\x04\x00\x00\x13\x88', protocol=1))

    def test_wrong_function(self):
        with self.assertRaisesRegex(ModbusError, 'Function code'):
            self.get_regs(mbap(b'\x04\x04\x00\x00\x13\x88'))

    def test_wrong_byte_count(self):
        with self.assertRaisesRegex(ModbusError, 'Jumlah byte'):
            self.get_regs(mbap(b'\x03\x02\x13\x88'))

    def test_modbus_exception(self):
        with self.assertRaisesRegex(ModbusError, 'exception code 2'):
            self.get_regs(mbap(b'\x83\x02'))

    def test_truncated_reply(self):
        with self.assertRaisesRegex(ModbusError, 'terpotong'):
            self.get_regs(mbap(b'\x03\x04\x00\x00\x13\x88')[:-2])

    def test_invalid_request_sends_nothing(self):
        sock=SocketFake(b'')
        with patch('gpro_dr164.protocol.socket.create_connection', return_value=sock):
            with ModbusTCP('127.0.0.1', 8899) as client:
                for args in [(0,0,2),(39,0,126),(39,65535,2)]:
                    with self.assertRaises(ValueError):
                        client.read_holding(*args)
        self.assertEqual(sock.requests,[])

    def test_kwh_profile(self):
        class Fake:
            def read_holding(self,slave,addr,count):
                self.assert_ = (slave,addr,count)
                return [0,5000]
        data, ev = read_profile(Fake(),39,'ADL400','energy')
        self.assertAlmostEqual(data['kwh'],50.0)
        self.assertIsNone(data['kw'])
        self.assertEqual(ev['kwh']['address'],0)


if __name__ == '__main__': unittest.main()
