"""Use only while the read-only listener is waiting."""
import serial
from serial.tools.list_ports import comports

ports = [p.device for p in comports() if (p.vid, p.pid) == (0x2C7C, 0x6005)
         and "AT Port" in p.description]
if len(ports) != 1:
    raise SystemExit("Expected one Quectel AT port")
with serial.Serial(ports[0], 115200, timeout=0.6, write_timeout=1) as modem:
    modem.write(b"AT+QGMR\r")
    reply = modem.read(256)
    if b"EC200AEUHAR01A24M16_01.200.01.200" not in reply or b"OK" not in reply:
        raise SystemExit("Unexpected firmware revision")
    modem.write(b"AT+QDOWNLOAD=1\r\n")
    print("Switch requested. Check the WTPTP listener.")
