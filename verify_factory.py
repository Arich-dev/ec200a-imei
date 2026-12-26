"""Compare a known original EC200A A24 backup against its factory label and live AT response."""
import argparse
import getpass
import hashlib
import re
from pathlib import Path


def verify_backup(data, digest, number):
    if len(data) != 0x1000000 or data[4:8] != b"HMIT":
        raise ValueError("Ожидался исходный дамп EC200A A24 размером 16 МиБ.")
    if hashlib.sha256(data).hexdigest() != digest.lower():
        raise ValueError("SHA-256 отличается от сохранённой суммы исходного дампа.")
    if not re.fullmatch(r"[0-9]{15}", number):
        raise ValueError("На заводской наклейке должны быть 15 цифр.")
    for start in (0xFE0000, 0xFF0000):
        block = data[start:start+0x10000]
        if block[:4] != bytes.fromhex("fecafeca") or block[0x1c:0x25] != b"IMEI.bin\0":
            raise ValueError("Неизвестная структура ReliableData.")
        if block[0x9c:0xab] != number.encode("ascii"):
            raise ValueError("Дамп не соответствует заводской наклейке.")
    if data[-0x20000:-0x10000] != data[-0x10000:]:
        raise ValueError("Копии ReliableData расходятся.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("backup", type=Path)
    parser.add_argument("sha256", help="SHA-256 recorded before the fault")
    parser.add_argument("--port", help="Optional AT port, e.g. COM11")
    args = parser.parse_args()
    number = getpass.getpass("Заводской IMEI с наклейки (ввод скрыт): ").strip()
    try:
        verify_backup(args.backup.read_bytes(), args.sha256, number)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
    print("Обе копии ReliableData совпадают с наклейкой и исходным SHA-256.")
    if args.port:
        import serial
        with serial.Serial(args.port, 115200, timeout=0.8, write_timeout=1) as modem:
            modem.write(b"AT+GSN\r")
            reply = modem.read(256)
            modem.write(b"AT+CEREG?\r")
            status = modem.read(256)
        match = re.search(rb"(?<!\d)\d{15}(?!\d)", reply)
        if not match:
            raise SystemExit("Нет корректного ответа AT+GSN.")
        print("IMEI совпадает с заводским:", match.group() == number.encode("ascii"))
        network = re.search(rb"\+CEREG: \d+,(\d+)", status)
        print("CEREG:", network.group(1).decode() if network else "нет ответа")


if __name__ == "__main__":
    main()
