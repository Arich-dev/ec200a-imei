"""Offline check without displaying device identifiers."""
from pathlib import Path
import hashlib
import struct
import sys


def inspect(path):
    data = Path(path).read_bytes()
    if len(data) != 0x1000000 or data[4:8] != b"HMIT":
        raise ValueError("Expected a 16 MiB image with TIMH")
    count, = struct.unpack_from("<I", data, 0x2C)
    if count != 9:
        raise ValueError("Unexpected image count")
    print("SHA-256", hashlib.sha256(data).hexdigest())
    for i in range(count):
        pos = 0x38 + 0x60 * i
        name = data[pos:pos+4][::-1].decode("ascii")
        following, address, _, size = struct.unpack_from("<4I", data, pos+4)
        expected = struct.unpack_from("<I", data, pos+0x60)[0] if i+1 < count else 0xFFFFFFFF
        if following != expected or not size or address+size > len(data):
            raise ValueError("Invalid descriptor")
        print(f"{name:4} 0x{address:08X} 0x{size:08X}")
    print("Last two blocks identical", data[-0x20000:-0x10000] == data[-0x10000:])
    return data


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("Usage: python inspect_dump.py dump.bin [second.bin]")
    first = inspect(sys.argv[1])
    if len(sys.argv) == 3:
        second = inspect(sys.argv[2])
        print("Different 64 KiB blocks", [hex(i) for i in range(0, len(first), 65536)
                                          if first[i:i+65536] != second[i:i+65536]])
