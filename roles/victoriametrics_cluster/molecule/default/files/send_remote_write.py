"""Send one small Prometheus Remote Write 1.0 batch with the standard library."""
import base64
import struct
import sys
import time
from urllib.request import Request, urlopen


def varint(value):
    encoded = bytearray()
    while value >= 128:
        encoded.append((value & 127) | 128)
        value >>= 7
    encoded.append(value)
    return bytes(encoded)


def message(field, body):
    return varint((field << 3) | 2) + varint(len(body)) + body


def snappy_literal(body):
    length = len(body) - 1
    assert 60 <= length < 256
    # Raw Snappy block containing a single literal.
    return varint(len(body)) + bytes([60 << 2, length]) + body


def main():
    url, username, metric = sys.argv[1:]
    password = sys.stdin.read().strip()
    timestamp = time.time_ns() // 1_000_000
    series = message(1, message(1, b'__name__') + message(2, metric.encode()))
    for offset, value in enumerate((20, 95, 25, 20)):
        sample = b'\x09' + struct.pack('<d', value) + b'\x10' + varint(timestamp + offset)
        series += message(2, sample)
    credentials = base64.b64encode(f'{username}:{password}'.encode()).decode()
    request = Request(url, data=snappy_literal(message(1, series)), headers={
        'Authorization': f'Basic {credentials}',
        'Content-Type': 'application/x-protobuf',
        'Content-Encoding': 'snappy',
        'X-Prometheus-Remote-Write-Version': '0.1.0',
    })
    with urlopen(request, timeout=10) as response:
        assert response.status == 204


if __name__ == '__main__':
    main()
