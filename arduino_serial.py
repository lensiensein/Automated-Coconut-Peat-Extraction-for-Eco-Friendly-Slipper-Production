import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, Optional

import serial
import serial.tools.list_ports


RELAY_PIN_TO_KEY = {
    8: "shredder",
    6: "pump1",
    2: "pump2",
    3: "conveyor",
    9: "servo_door",
    13: "solenoid",
    5: "stove",
    7: "mixer",
    15: "fan",
    10: "stepper",
}





RELAY_KEY_TO_PIN = {v: k for k, v in RELAY_PIN_TO_KEY.items()}



@dataclass
class ArduinoStatus:
    # keys correspond to the mapped relay pins and stepper status.
    values: Dict[str, int]

    @classmethod
    def empty(cls) -> "ArduinoStatus":
        return cls(values={k: 0 for k in RELAY_PIN_TO_KEY.values()})


class ArduinoSerial:
    """Serial protocol (default assumptions):

    Arduino -> Python status line examples (choose what matches Arduino later):
      1) "2=1,3=0,6=1,8=0,9=1"  (pin=value)
      2) "shredder=1,pump1=0,pump2=1,conveyor=0,servo_door=1"

    Python -> Arduino control command (single character per relay action):
      'S' shredder toggle/on
      'P' pump1 on
      'p' pump2 on
      'C' conveyor on
      'D' servo door on
      'F' fan relay

    And '0' / '1' suffix for value:
      e.g. "S1" means shredder=1, "S0" shredder=0

    Stop-all sends: "ALL0"

    Autodetect:
      connects to the first port whose description/name contains "arduino" or "usb".
    """

    def __init__(
        self,
        on_status: Optional[Callable[[ArduinoStatus], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
        on_event: Optional[Callable[[str], None]] = None,
    ):
        self.on_status = on_status
        self.on_error = on_error
        self.on_event = on_event
        self._ser: Optional[serial.Serial] = None

        self._read_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

        self.status = ArduinoStatus.empty()

    @staticmethod
    def autodetect_port(debug: bool = False) -> Optional[str]:
        ports = list(serial.tools.list_ports.comports())
        if debug:
            print("[ArduinoSerial] Detected serial ports:")
            for p in ports:
                print("  ", p.device, "|", p.description, "|", p.manufacturer)
        if not ports:
            return None


        # Priority: Arduino-like
        candidates = []
        for p in ports:
            s = f"{p.device} {p.description} {p.manufacturer}".lower()
            if "arduino" in s:
                candidates.append(p)

        if not candidates:
            for p in ports:
                s = f"{p.device} {p.description} {p.manufacturer}".lower()
                if "usb" in s:
                    candidates.append(p)

        return (candidates[0].device if candidates else ports[0].device)

    def connect(self, port: Optional[str] = None, baudrate: int = 115200, timeout: float = 0.2) -> None:
        if self._ser and self._ser.is_open:
            return

        if port is None:
            port = self.autodetect_port(debug=True)
        if not port:
            # include all available ports in the error for troubleshooting
            ports = list(serial.tools.list_ports.comports())
            port_list = ", ".join([p.device for p in ports]) if ports else "<none>"
            raise RuntimeError(f"No suitable serial port found. Available ports: {port_list}")


        self._ser = serial.Serial(port=port, baudrate=baudrate, timeout=timeout)
        self._start_reader_thread()

    def disconnect(self) -> None:
        self._stop_event.set()
        if self._read_thread and self._read_thread.is_alive():
            self._read_thread.join(timeout=1.0)

        if self._ser:
            try:
                self._ser.close()
            except Exception:
                pass
        self._ser = None
        self._stop_event.clear()

    def _start_reader_thread(self) -> None:
        self._stop_event.clear()
        self._read_thread = threading.Thread(target=self._read_loop, daemon=True)
        self._read_thread.start()

    def _read_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                if not self._ser or not self._ser.is_open:
                    time.sleep(0.1)
                    continue

                raw = self._ser.readline().decode("utf-8", errors="ignore").strip()
                if not raw:
                    continue

                if raw in {"ESTOP", "RESET_OK", "RESET_BLOCKED"}:
                    if self.on_event:
                        self.on_event(raw)
                    continue

                st = self._parse_status_line(raw)
                if st is not None:
                    self.status = st
                    if self.on_status:
                        self.on_status(st)

            except Exception as e:
                if self.on_error:
                    self.on_error(str(e))
                time.sleep(0.5)

    def _parse_status_line(self, line: str) -> Optional[ArduinoStatus]:
        # Remove common prefixes
        s = line.strip()
        if s.lower().startswith("s:"):
            s = s[2:].strip()
        if s.lower().startswith("status:"):
            s = s.split(":", 1)[1].strip()
        if not s:
            return None

        values: Dict[str, int] = {}

        # Case A: pin=value list
        if "=" in s and any(ch.isdigit() for ch in s.split("=")[0]):
            parts = [p for p in s.replace(";", ",").split(",") if p.strip()]
            for part in parts:
                if "=" not in part:
                    continue
                left, right = part.split("=", 1)
                left = left.strip()
                right = right.strip()
                if not left:
                    continue
                try:
                    pin = int(left)
                    val = 1 if right.endswith("1") or right == "1" else 0
                    key = RELAY_PIN_TO_KEY.get(pin)
                    if key:
                        values[key] = val
                except ValueError:
                    continue

        # Case B: key=value list
        else:
            parts = [p for p in s.replace(";", ",").split(",") if p.strip()]
            for part in parts:
                if "=" not in part:
                    continue
                key, right = part.split("=", 1)
                key = key.strip()
                right = right.strip()
                if key in RELAY_KEY_TO_PIN:
                    values[key] = 1 if right.endswith("1") or right == "1" else 0
                # allow Arduino-friendly names
                aliases = {
                    "servo door": "servo_door",
                    "servo_door": "servo_door",
                }
                if key in aliases and aliases[key] in RELAY_KEY_TO_PIN:
                    values[aliases[key]] = 1 if right.endswith("1") or right == "1" else 0

        if not values:
            return None

        # Fill missing with previous
        merged = dict(self.status.values)
        merged.update(values)
        return ArduinoStatus(values=merged)

    def send_relay(self, relay_key: str, value: int) -> None:
        # relay_key must be present in cmd_map.
        if value not in (0, 1):
            raise ValueError("value must be 0 or 1")
        if not self._ser:
            raise RuntimeError("Serial not connected")

        cmd_map = {
            "shredder": "S",
            "pump1": "P",
            "pump2": "p",
            "conveyor": "C",
            "servo_door": "D",
            "solenoid": "V",
            "stove": "H",
            "mixer": "M",
            "fan": "F",
        }
        if relay_key not in cmd_map:
            raise ValueError(f"Unknown relay_key: {relay_key}")

        payload = f"{cmd_map[relay_key]}{value}"  # e.g. S1
        self._ser.write((payload + "\n").encode("utf-8"))

    def send_stepper(self, direction: int) -> None:
        if direction not in (-1, 0, 1):
            raise ValueError("direction must be -1, 0, or 1")
        if not self._ser:
            raise RuntimeError("Serial not connected")

        command = "0" if direction == 0 else ("1" if direction == 1 else "2")
        self._ser.write(f"K{command}\n".encode("utf-8"))

    def stop_all(self) -> None:
        if not self._ser:
            raise RuntimeError("Serial not connected")
        # Protocol assumption: ALL0
        self._ser.write(b"ALL0\n")

    def emergency_stop(self) -> None:
        if not self._ser:
            raise RuntimeError("Serial not connected")
        self._ser.write(b"ESTOP\nALL0\n")

    def reset_emergency_stop(self) -> None:
        if not self._ser:
            raise RuntimeError("Serial not connected")
        self._ser.write(b"RESET\n")
