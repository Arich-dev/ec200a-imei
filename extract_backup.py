"""Extract A24 recovery inputs exclusively from a matching pre-failure backup."""
import argparse
import getpass
from pathlib import Path
import struct

from verify_factory import verify_backup

LAYOUT = (
    ("TIMH", 0, 0x13B4), ("RBLR", 0x40000, 0x10000),
    ("RBLI", 0x30000, 0x10000), ("LOGO", 0x50000, 0x10000),
    ("OSLO", 0x60000, 0x680000), ("GRBI", 0x730000, 0x110000),
    ("RFBN", 0x840000, 0x10000), ("UPTE", 0xF10000, 0x30000),
    ("OBMI", 0x6000, 0x14A4C),
)


def extract(data, digest, label, dest):
    verify_backup(data, digest, label)
    if struct.unpack_from("<I", data, 0x2C)[0] != len(LAYOUT):
        raise ValueError("Unexpected TIMH table length")
    for index, expected in enumerate(LAYOUT):
        pos = 0x38 + index * 0x60
        name = data[pos:pos+4][::-1].decode("ascii")
        following, start, _, size = struct.unpack_from("<4I", data, pos+4)
        next_id = struct.unpack_from("<I", data, pos+0x60)[0] if index < 8 else 0xFFFFFFFF
        if (name, start, size) != expected or following != next_id:
            raise ValueError("Unexpected TIMH table")
    if data[0x3D0:0x3D4] != b"XFTH" or struct.unpack_from("<I", data, 0x3E0)[0] != 0x36C:
        raise ValueError("Unexpected HTFX record")
    dest.mkdir()
    for name, start, size in LAYOUT:
        (dest / (name + ".bin")).write_bytes(data[start:start+size])
    (dest / "FLCN").mkdir()
    (dest / "FLCN/hotfix.bin").write_bytes(data[0x3E4:0x750])
    (dest / "RD-tail.bin").write_bytes(data[0xFE0000:0xFF0000])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("backup", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        extract(args.backup.read_bytes(), args.sha256,
                getpass.getpass("Заводской IMEI с наклейки: ").strip(), args.destination)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
    print("Проверенная копия извлечена в", args.destination)
