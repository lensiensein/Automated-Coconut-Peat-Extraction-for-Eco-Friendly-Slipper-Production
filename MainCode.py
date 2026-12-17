import sys
import os

# ---- WinError 1337 mitigation (prevents ML libs from probing git metadata on other drives) ----
# Must run before importing ultralytics/torch/transformers/huggingface.
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HOME", os.path.join(os.path.dirname(__file__), ".hf_home"))
os.environ.setdefault("TRANSFORMERS_CACHE", os.path.join(os.path.dirname(__file__), ".hf_home", "transformers"))
os.environ.setdefault("TORCH_HOME", os.path.join(os.path.dirname(__file__), ".torch"))
# Disable common git discovery paths (some libs call into gitpython / heuristics)
os.environ.setdefault("GIT_PYTHON_REFRESH", "0")
os.environ.setdefault("GIT_DISCOVERY_ACROSS_FILESYSTEM", "0")
os.environ.setdefault(
    "ULTRALYTICS_SETTINGS_PATH",
    os.path.join(os.path.dirname(__file__), ".ultralytics"),
)

# ----------------------------------------------------------------------------------------------

import cv2
import numpy as np


from PyQt6.QtWidgets import QApplication, QMainWindow, QMessageBox
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QSettings
from PyQt6.QtGui import QImage, QPixmap


# Import YOLO lazily to avoid WinError 1337 caused by ultralytics git probing at import time.
# We set up a safe cwd and env vars before importing.
YOLO = None


from ui_mainwindow import Ui_MainWindow
from arduino_serial import ArduinoSerial


class MainWindow(QMainWindow):
    arduino_event_received = pyqtSignal(str)


    def _go_to_page(self, index: int):
        # QStackedWidget lives on the UI object
        self.ui.stack.setCurrentIndex(index)

    def _select_color_and_go(self, color: str):
        self.selected_color = color
        self._go_to_page(1)
        if self._auto_selecting_color:
            self._auto_selecting_color = False
            self._start_automatic_process()

    def cancel_automatic_color_selection(self):
        self._auto_selecting_color = False
        self._go_to_page(1)
        self.ui.lblDetection.setText("Detection : STOPPED")
        self.ui.lblResult.setText("Result : NONE")


    def _update_relay_label(self, values: dict):
        # Relay statuses should appear below the coconut result (lblResult).
        def fmt(k: str) -> str:
            v = int(values.get(k, 0))
            state = "Running" if v == 1 else "Stopped"
            return f"{k.replace('_', ' ')}: {state}"

        text = (
            "Relays: "
            + " | ".join(
                [
                    fmt("shredder"),
                    fmt("pump1"),
                    fmt("pump2"),
                    fmt("conveyor"),
                    fmt("servo_door"),
                    fmt("solenoid"),
                    fmt("stove"),
                    fmt("mixer"),
                    fmt("fan"),
                ]
            )
        )
        self.ui.lblRelays.setText(text)


    def manual_scan_coconut(self):
        # Toggle manual scanning. No actuation in this mode.
        try:
            if not getattr(self, "manual_scanning_running", False):
                if self.emergency_stopped:
                    self.ui.lblDetection.setText("Detection : RESET EMERGENCY STOP FIRST")
                    return
                self.manual_scanning_running = True
                self._manual_detected_once = False
                self.ui.lblDetection.setText("Detection : RUNNING (MANUAL)")
                self.ui.lblResult.setText("Result : —")
                if hasattr(self.ui, "lblStatus"):
                    self.ui.lblStatus.setText("Status: SCANNING")

                self.start_camera()
            else:
                self.manual_scanning_running = False
                self._manual_detected_once = False
                self.ui.lblDetection.setText("Detection : MANUAL STOPPED")
                self.ui.lblResult.setText("Result : NONE")
                self.stop_camera()

        except Exception as e:
            self.ui.lblDetection.setText(f"Detection : UI ERROR: {e}")



    def manual_dispense_toggle(self, color: str):
        # Assumption mapping:
        # brown -> pump1 ON, black -> pump2 ON
        relay = "pump1" if color.lower() == "brown" else "pump2"

        try:
            if self.emergency_stopped:
                self.ui.lblDetection.setText("Detection : RESET EMERGENCY STOP FIRST")
                return
            # Toggle behavior using local UI state (deterministic even if Arduino status lags).
            currently_on = bool(self._manual_relays.get(relay, False))
            if currently_on:
                self._manual_relays[relay] = False
                self.arduino.send_relay(relay, 0)
                self.ui.lblDetection.setText(f"Detection : DISPENSE {color.upper()} (OFF)")
            else:
                self._manual_relays[relay] = True
                self.arduino.send_relay(relay, 1)
                self.ui.lblDetection.setText(
                    f"Detection : DISPENSE {color.upper()} ({relay.upper()} ON)"
                )
        except Exception as e:
            self.ui.lblDetection.setText(f"Detection : SERIAL ERROR: {e}")


    def manual_shred_toggle(self):
        try:
            if self.emergency_stopped:
                self.ui.lblDetection.setText("Detection : RESET EMERGENCY STOP FIRST")
                return
            currently_on = bool(self._manual_relays.get("shredder", False))
            if currently_on:
                self._manual_relays["shredder"] = False
                self.arduino.send_relay("shredder", 0)
                self.ui.lblDetection.setText("Detection : SHRED (OFF)")
            else:
                self._manual_relays["shredder"] = True
                self.arduino.send_relay("shredder", 1)
                self.ui.lblDetection.setText("Detection : SHRED (SHREDDER ON)")
        except Exception as e:
            self.ui.lblDetection.setText(f"Detection : SERIAL ERROR: {e}")


    def manual_conveyor_toggle(self):
        # Toggle conveyor relay ON/OFF.
        try:
            if (
                self.automatic_running
                or self.ui.stack.currentWidget() is not self.ui.pageManual
            ):
                self.ui.lblDetection.setText(
                    "Detection : CONVEYOR REQUIRES MANUAL MODE"
                )
                return
            if self.emergency_stopped:
                self.ui.lblDetection.setText("Detection : RESET EMERGENCY STOP FIRST")
                return
            currently_on = bool(self._manual_relays.get("conveyor", False))
            value = 0 if currently_on else 1
            self.arduino.send_relay("conveyor", value)
            self._manual_relays["conveyor"] = bool(value)
            self._manual_conveyor_on = bool(value)
            self.ui.lblDetection.setText(
                f"Detection : CONVEYOR ({'ON' if value else 'OFF'})"
            )
        except Exception as e:
            self.ui.lblDetection.setText(f"Detection : SERIAL ERROR: {e}")

    def manual_solenoid_toggle(self):
        self.manual_relay_toggle("solenoid", "SOLENOID")

    def manual_stove_toggle(self):
        self.manual_relay_toggle("stove", "STOVE")

    def manual_mixer_toggle(self):
        self.manual_relay_toggle("mixer", "MIXER")

    def manual_relay_toggle(self, relay: str, label: str):
        try:
            if self.emergency_stopped:
                self.ui.lblDetection.setText("Detection : RESET EMERGENCY STOP FIRST")
                return
            currently_on = bool(self._manual_relays.get(relay, False))
            value = 0 if currently_on else 1
            self.arduino.send_relay(relay, value)
            self._manual_relays[relay] = not currently_on
            self.ui.lblDetection.setText(
                f"Detection : {label} ({'ON' if value else 'OFF'})"
            )
        except Exception as e:
            self.ui.lblDetection.setText(f"Detection : SERIAL ERROR: {e}")

    def manual_stepper_toggle(self, direction: int):
        try:
            if self.emergency_stopped:
                self.ui.lblDetection.setText("Detection : RESET EMERGENCY STOP FIRST")
                return

            if self._manual_stepper_direction == direction:
                direction = 0

            self.arduino.send_stepper(direction)
            self._manual_stepper_direction = direction
            names = {1: "CLOCKWISE", -1: "COUNTER-CLOCKWISE", 0: "STOPPED"}
            self.ui.lblDetection.setText(
                f"Detection : STEPPER {names[self._manual_stepper_direction]}"
            )
        except Exception as e:
            self.ui.lblDetection.setText(f"Detection : SERIAL ERROR: {e}")


    def manual_servo_door_toggle(self):
        # Pulse servo to 90° for 1 second, then return to 0.
        # Press again during pulse => immediate OFF + cancel scheduled reset.
        try:
            if self.emergency_stopped:
                self.ui.lblDetection.setText("Detection : RESET EMERGENCY STOP FIRST")
                return
            if self._manual_servo_pulse_running:
                # cancel in-flight pulse => turn relay off immediately
                self._manual_servo_timer_token += 1
                self.arduino.send_relay("servo_door", 0)
                self._manual_servo_pulse_running = False
                self._manual_relays["servo_door"] = False
                self.ui.lblDetection.setText("Detection : SERVO DOOR (CANCEL / OFF)")
                return

            # start pulse
            # Start only this relay (do not affect other running relays).
            self._manual_servo_pulse_running = True
            self._manual_relays["servo_door"] = True

            self._manual_servo_timer_token += 1
            token = self._manual_servo_timer_token

            self.arduino.send_relay("servo_door", 1)
            self.ui.lblDetection.setText("Detection : SERVO DOOR (90°)")


            # 1 second pulse, then off (only if not canceled)
            def _reset_if_token_matches():
                if token != self._manual_servo_timer_token:
                    return
                try:
                    self.arduino.send_relay("servo_door", 0)
                except Exception:
                    pass
                self._manual_servo_pulse_running = False
                self.ui.lblDetection.setText("Detection : SERVO DOOR (0°)")

            QTimer.singleShot(1000, _reset_if_token_matches)
        except Exception as e:
            self.ui.lblDetection.setText(f"Detection : SERIAL ERROR: {e}")

    def _stop_running_processes(self):
        self.automatic_running = False
        self._auto_step = 0
        self._auto_detected_once = False
        self._queued_coconut_result = None
        self._continuous_queue_armed = False
        self._auto_selecting_color = False
        self.manual_scanning_running = False
        self._manual_detected_once = False
        self._clear_auto_timer()
        self._stop_remaining_timer("Remaining time: —")

        for relay in self._manual_relays:
            self._manual_relays[relay] = False
        self._manual_servo_timer_token += 1
        self._manual_servo_pulse_running = False
        self._manual_conveyor_on = False
        self._manual_stepper_direction = 0
        self.stop_camera()

    def manual_stop_all(self):
        self._stop_running_processes()
        try:
            self.arduino.stop_all()
            self.ui.lblDetection.setText("Detection : STOPPED (ALL RELAYS OFF)")
        except Exception as e:
            self.ui.lblDetection.setText(f"Detection : SERIAL ERROR: {e}")

    def _load_machine_settings(self):
        self._machine_timing_attributes = {
            "accept_conveyor": ("AUT_ACCEPT_CONVEYOR_SEC", 7),
            "accept_servo": ("AUT_ACCEPT_SERVO_SEC", 2),
            "reject_conveyor": ("AUT_REJECT_CONVEYOR_SEC", 2),
            "reject_servo": ("AUT_REJECT_SERVO_SEC", 2),
            "process_pause": ("AUT_PROCESS_PAUSE_SEC", 2),
            "shredder": ("AUT_SHREDDER_SEC", 10),
            "pump": ("AUT_PUMP_SEC", 10),
            "mixer": ("AUT_MIXER_SEC", 30),
            "stepper": ("AUT_STEPPER_SEC", 5),
            "press": ("AUT_PRESS_SEC", 10),
            "cutting": ("AUT_CUTTING_SEC", 15),
            "heating": ("AUT_HEATING_SEC", 30),
            "fan": ("AUT_FAN_SEC", 60),
        }
        self.machine_settings = QSettings("CoconutUI", "CoconutMachineControl")

        for key, (attribute, default) in self._machine_timing_attributes.items():
            settings_key = f"timings/{key}"
            legacy_keys = {
                "reject_servo": "timings/servo_pulse",
                "cutting": "timings/solenoid_heating",
            }
            if (
                not self.machine_settings.contains(settings_key)
                and key in legacy_keys
                and self.machine_settings.contains(legacy_keys[key])
            ):
                value = self.machine_settings.value(
                    legacy_keys[key], default, type=int
                )
                self.machine_settings.setValue(settings_key, value)
            else:
                value = self.machine_settings.value(settings_key, default, type=int)
            spin_box = self.ui.machineSettingInputs[key]
            spin_box.setValue(value)
            value = spin_box.value()
            self.machine_settings.setValue(settings_key, value)
            setattr(self, attribute, value)

        self.ui.checkContinuousConveyor.setChecked(
            self.machine_settings.value("continuous_conveyor", False, type=bool)
        )
        self.ui.checkContinuousMode.setChecked(
            self.machine_settings.value("continuous_mode", False, type=bool)
        )
        self.ui.checkCameraPreviewAfterAccept.setChecked(
            self.machine_settings.value(
                "camera_preview_after_accept", False, type=bool
            )
        )

        for key, spin_box in self.ui.machineSettingInputs.items():
            spin_box.valueChanged.connect(
                self._machine_setting_callback(key)
            )
        self.ui.checkContinuousConveyor.toggled.connect(
            lambda enabled: self.machine_settings.setValue(
                "continuous_conveyor", enabled
            )
        )
        self.ui.checkContinuousMode.toggled.connect(
            lambda enabled: self.machine_settings.setValue(
                "continuous_mode", enabled
            )
        )
        self.ui.checkCameraPreviewAfterAccept.toggled.connect(
            lambda enabled: self.machine_settings.setValue(
                "camera_preview_after_accept", enabled
            )
        )

    def _machine_setting_callback(self, key: str):
        return lambda value: self._save_machine_timing(key, value)

    def _save_machine_timing(self, key: str, value: int):
        attribute, _ = self._machine_timing_attributes[key]
        setattr(self, attribute, value)
        self.machine_settings.setValue(f"timings/{key}", value)

    def __init__(self):
        super().__init__()

        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.emergency_stopped = False
        self._reset_pending = False
        self.arduino_event_received.connect(self._handle_arduino_event)

        self.setMinimumSize(960, 540)
        self.showFullScreen()


        self.setWindowTitle("Automated Coco Peat Extraction System for Eco-Friendly Sole Production")

        # Configure camera preview
        self.ui.cameraLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ui.cameraLabel.setScaledContents(False)

        # Initial Status
        self.ui.lblDetection.setText("Detection : STOPPED")
        self.ui.lblRelays.setText("Relays: waiting...")
        if hasattr(self.ui, "lblStatus"):
            self.ui.lblStatus.setText("Status: IDLE")
        self.ui.lblRemaining.setText("Remaining time: —")

        # lblGreen exists only if the .ui has it.
        if hasattr(self.ui, "lblGreen"):
            self.ui.lblGreen.setText("Green Area : 0%")



        # Camera Variables
        self.cap = None
        self.running = False  # camera running flag

        # Automatic pipeline state
        self.automatic_running = False
        self._auto_step = 0
        self._auto_detected_once = False
        self._queued_coconut_result: str | None = None
        self._continuous_queue_armed = False
        self._auto_selecting_color = False
        self._next_timer: QTimer | None = None
        self._remaining_seconds = 0

        # Manual scan state
        self.manual_scanning_running = False
        self._manual_detected_once = False


        # Automatic process timings (seconds)
        self._load_machine_settings()

        # Timer
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self._remaining_timer = QTimer(self)
        self._remaining_timer.timeout.connect(self._update_remaining_time)

        # Connect Buttons
        self.ui.btnAutomatic.clicked.connect(self.start_automatic)
        self.ui.btnEmergencyStop.clicked.connect(self.emergency_stop)
        self.ui.btnReset.clicked.connect(self.reset_system)
        self.ui.btnSettings.clicked.connect(lambda: self._go_to_page(3))
        self.ui.btnSettingsBack.clicked.connect(lambda: self._go_to_page(1))
        self.ui.btnCloseApplication.clicked.connect(self.close)
        self.ui.btnMainCloseApplication.clicked.connect(self.close)


        # Selected color for AUTO dispense
        self.selected_color = "brown"

        # Navigation: Color -> Main -> Manual
        self.ui.btnManual.clicked.connect(lambda: self._go_to_page(2))

        self.ui.btnColorBrown.clicked.connect(lambda: self._select_color_and_go("brown"))
        self.ui.btnColorBlack.clicked.connect(lambda: self._select_color_and_go("black"))
        self.ui.btnColorBack.clicked.connect(self.cancel_automatic_color_selection)

        self.ui.btnGoBack.clicked.connect(lambda: self._go_to_page(1))

        # Manual action buttons
        self.ui.btnScanCoconut.clicked.connect(self.manual_scan_coconut)

        # relay toggle state (manual mode)
        # Use local UI state to make toggles deterministic even if Arduino status updates lag.
        self._manual_relays = {
            "conveyor": False,
            "shredder": False,
            "pump1": False,
            "pump2": False,
            "servo_door": False,
            "solenoid": False,
            "stove": False,
            "mixer": False,
            "fan": False,
        }

        self._manual_conveyor_on = False
        self._manual_stepper_direction = 0
        self._manual_servo_pulse_running = False
        self._manual_servo_timer_token = 0


        self.ui.btnConveyor.clicked.connect(self.manual_conveyor_toggle)
        self.ui.btnDispenseBrown.clicked.connect(lambda: self.manual_dispense_toggle("brown"))
        self.ui.btnDispenseBlack.clicked.connect(lambda: self.manual_dispense_toggle("black"))
        self.ui.btnShred.clicked.connect(self.manual_shred_toggle)
        self.ui.btnServoDoor.clicked.connect(self.manual_servo_door_toggle)
        self.ui.btnSolenoid.clicked.connect(self.manual_solenoid_toggle)
        self.ui.btnStove.clicked.connect(self.manual_stove_toggle)
        self.ui.btnMixer.clicked.connect(self.manual_mixer_toggle)
        self.ui.btnStepperCW.clicked.connect(lambda: self.manual_stepper_toggle(1))
        self.ui.btnStepperCCW.clicked.connect(lambda: self.manual_stepper_toggle(-1))
        self.ui.btnFan.clicked.connect(lambda: self.manual_relay_toggle("fan", "FAN"))
        self.ui.btnStopAll.clicked.connect(self.manual_stop_all)


        # YOLO model (loaded once, lazily)
        self.yolo_model = None
        try:
            # Import here (after app start). This avoids ultralytics import-time git probing.
            global YOLO
            if YOLO is None:
                from ultralytics import YOLO as _YOLO  # type: ignore
                YOLO = _YOLO

            model_path = os.path.join(
                os.path.dirname(__file__), "my_model", "my_model.pt"
            )
            self.yolo_model = YOLO(model_path)
            self.ui.lblDetection.setText("Detection : YOLO LOADED")
        except Exception as e:
            self.ui.lblDetection.setText(f"Detection : YOLO LOAD ERROR ({e})")


        # Arduino serial
        self.arduino = ArduinoSerial(
            on_status=lambda st: self._update_relay_label(st.values),
            on_event=self.arduino_event_received.emit,
        )

        try:
            self.arduino.connect(port=None, baudrate=115200)
            self.ui.lblDetection.setText("Detection : ARDUINO CONNECTED")
        except Exception as e:
            self.ui.lblDetection.setText(f"Detection : ARDUINO NOT CONNECTED ({e})")

    ############################################################
    def start_camera(self):
        if self.running:
            return

        # Use an external USB camera instead of the laptop built-in camera.
        # Index 0 is usually the first USB camera when plugged in.
        # If your USB camera is different, adjust CAPTURE_INDEX.
        # Force USB camera only (avoid laptop front camera).
        # If your USB camera is enumerated as 0 on your machine, change to 0.
        CAPTURE_INDEX = 1

        self.cap = cv2.VideoCapture(CAPTURE_INDEX, cv2.CAP_DSHOW)

        if not self.cap.isOpened():
            # Fallback to index 0 if USB camera index guess was wrong.
            CAPTURE_INDEX = 0
            self.cap = cv2.VideoCapture(CAPTURE_INDEX, cv2.CAP_DSHOW)

        if not self.cap.isOpened():
            self.ui.lblDetection.setText("Detection : CAMERA ERROR")
            self.ui.lblResult.setText("Result : CAMERA NOT FOUND")
            self.ui.lblRelays.setText("Relays: —")
            return


        self.running = True
        self.timer.start(30)
        self.ui.lblDetection.setText("Detection : RUNNING")

    ############################################################
    def stop_camera(self):
        self.running = False
        self.timer.stop()

        if self.cap is not None:
            self.cap.release()
            self.cap = None

        self.ui.cameraLabel.clear()
        self.ui.cameraLabel.setText("LIVE CAMERA FEED")

        self.ui.lblDetection.setText("Detection : STOPPED")
        if hasattr(self.ui, "lblGreen"):
            self.ui.lblGreen.setText("Green Area : 0%")
        # relay line is lblRelays (Arduino thread owns it)


    ############################################################
    def _clear_auto_timer(self):
        if self._next_timer is not None:
            try:
                self._next_timer.stop()
            except Exception:
                pass
            self._next_timer = None

    def _start_remaining_timer(self, seconds: int):
        self._remaining_seconds = seconds
        self._render_remaining_time()
        self._remaining_timer.start(1000)

    def _update_remaining_time(self):
        if not self.automatic_running:
            self._remaining_timer.stop()
            return
        self._remaining_seconds = max(0, self._remaining_seconds - 1)
        self._render_remaining_time()
        if self._remaining_seconds == 0:
            self._remaining_timer.stop()

    def _render_remaining_time(self):
        minutes, seconds = divmod(self._remaining_seconds, 60)
        self.ui.lblRemaining.setText(
            f"Remaining time: {minutes:02d}:{seconds:02d}"
        )

    def _stop_remaining_timer(self, message: str):
        if hasattr(self, "_remaining_timer"):
            self._remaining_timer.stop()
        self._remaining_seconds = 0
        if hasattr(self.ui, "lblRemaining"):
            self.ui.lblRemaining.setText(message)

    def start_automatic(self):
        if self.emergency_stopped:
            self.ui.lblDetection.setText("Detection : RESET EMERGENCY STOP FIRST")
            return
        if self.automatic_running:
            return
        self._auto_selecting_color = True
        self.ui.stack.setCurrentIndex(0)
        self.ui.lblResult.setText("Result : SELECT DISPENSING COLOR")
        self.ui.lblDetection.setText("Detection : SELECT COLOR FOR AUTO")
        self._stop_remaining_timer("Remaining time: —")

    def _start_automatic_process(self):
        if self.emergency_stopped:
            self.ui.lblDetection.setText("Detection : RESET EMERGENCY STOP FIRST")
            return
        if self.automatic_running:
            return
        self.automatic_running = True
        self._auto_step = 0
        self._auto_detected_once = False
        self._queued_coconut_result = None
        self._continuous_queue_armed = False

        try:
            self.arduino.stop_all()
        except Exception as e:
            self.automatic_running = False
            self.ui.lblDetection.setText(f"Detection : AUTO START ERROR: {e}")
            return

        self.ui.lblResult.setText("Result : —")
        self.ui.lblDetection.setText("Detection : RUNNING (AUTO)")
        self.ui.lblRemaining.setText("Remaining time: Waiting for coconut")
        self.start_camera()
        if not self.running:
            self.automatic_running = False
            self._stop_remaining_timer("Remaining time: —")

    def emergency_stop(self):
        self._enter_emergency_stop(send_command=True)

    def _enter_emergency_stop(self, send_command: bool):
        self.emergency_stopped = True
        self._reset_pending = False
        self._stop_running_processes()
        self.ui.stack.setCurrentIndex(1)
        status = "Detection : EMERGENCY STOPPED"
        if send_command:
            try:
                self.arduino.emergency_stop()
            except Exception as e:
                status = f"Detection : EMERGENCY STOPPED (SERIAL ERROR: {e})"
        self.ui.lblResult.setText("Result : EMERGENCY STOP")
        self.ui.lblDetection.setText(status)

    def _handle_arduino_event(self, event: str):
        if event == "ESTOP":
            self._enter_emergency_stop(send_command=False)
        elif event == "RESET_OK":
            reset_was_requested = self._reset_pending
            self._reset_pending = False
            if not reset_was_requested:
                self._stop_running_processes()
            self.emergency_stopped = False
            self.ui.stack.setCurrentIndex(1)
            if not self.automatic_running:
                self.ui.lblDetection.setText("Detection : STOPPED")
                self.ui.lblResult.setText("Result : NONE")
        elif event == "RESET_BLOCKED":
            self._reset_pending = False
            self._stop_running_processes()
            self.emergency_stopped = True
            self.ui.stack.setCurrentIndex(1)
            self.ui.lblDetection.setText(
                "Detection : RELEASE PHYSICAL STOP, THEN RESET"
            )
            self.ui.lblResult.setText("Result : EMERGENCY STOP")

    def reset_system(self):
        # Stop everything, request an Arduino reset, and return to the main screen.
        was_emergency_stopped = self.emergency_stopped
        self._stop_running_processes()
        self._reset_pending = True
        self.ui.stack.setCurrentIndex(1)
        if was_emergency_stopped:
            self.ui.lblDetection.setText("Detection : WAITING FOR STOP RESET")
        else:
            self.ui.lblDetection.setText("Detection : STOPPED")
            self.ui.lblResult.setText("Result : NONE")
        try:
            self.arduino.stop_all()
            self.arduino.reset_emergency_stop()
        except Exception as e:
            self._reset_pending = False
            self.emergency_stopped = True
            self.ui.lblDetection.setText(f"Detection : RESET FAILED (SERIAL ERROR: {e})")
        if hasattr(self.ui, "lblGreen"):
            self.ui.lblGreen.setText("Green Area : 0%")

    def _schedule_next(self, delay_sec: float, callback):
        self._clear_auto_timer()
        t = QTimer()
        t.setSingleShot(True)
        t.timeout.connect(callback)
        self._next_timer = t
        t.start(int(delay_sec * 1000))




    ############################################################
    def update_frame(self):
        if not self.running:
            return
        if self.cap is None:
            return

        ret, frame = self.cap.read()
        if not ret:
            return

        # We'll draw + overlay YOLO boxes in the same frame-space that YOLO returns.
        # Then we convert the SAME annotated frame to Qt pixmap with the exact same scaling math.
        display = frame.copy()

        # Track how the frame maps into the QLabel (KeepAspectRatio).
        # We'll also apply a small vertical correction because your box is observed to be offset downward.
        label_rect = self.ui.cameraLabel.contentsRect()
        label_w = max(1, label_rect.width())
        label_h = max(1, label_rect.height())
        frame_h, frame_w = display.shape[:2]

        scale = min(label_w / frame_w, label_h / frame_h)
        disp_w = int(round(frame_w * scale))
        disp_h = int(round(frame_h * scale))
        off_x = (label_w - disp_w) // 2
        off_y = (label_h - disp_h) // 2

        # Empirical correction: when boxes appear too LOW, we move them UP in display-space.
        # Tune this value.
        y_offset_px = 25  # pixels in original-frame coordinates to shift bbox upward



        # ---------------- Auto overexposure compensation (sunlight) ----------------

        # The goal is to darken only when the frame is too bright, so YOLO + preview are stable.
        # This runs entirely in software (no camera driver support required).
        try:
            # Use Y channel (luminance) in YCrCb (more robust than raw RGB brightness)
            ycrcb = cv2.cvtColor(display, cv2.COLOR_BGR2YCrCb)
            y = ycrcb[:, :, 0].astype(np.float32)
            mean_y = float(np.mean(y))

            # Heuristic thresholds: tune if needed
            # mean_y ~ 0..255 where higher means brighter/overexposed
            BRIGHT_MEAN_Y = 165.0

            if mean_y > BRIGHT_MEAN_Y:
                # Darken with gamma < 1.0. Map brightness above threshold to gamma range.
                # Example: mean_y=165 -> gamma~1.0, mean_y=240 -> gamma~0.65
                t = (mean_y - BRIGHT_MEAN_Y) / (255.0 - BRIGHT_MEAN_Y)
                t = max(0.0, min(1.0, t))
                gamma = 1.0 - 0.35 * t  # [1.0 .. 0.65]

                # Build LUT for speed
                inv_gamma = 1.0 / max(gamma, 0.2)
                table = (np.linspace(0, 1, 256) ** inv_gamma) * 255.0
                table = np.clip(table, 0, 255).astype(np.uint8)

                display = cv2.LUT(display, table)
        except Exception:
            # Never break the pipeline due to enhancement failures
            pass


        # YOLO detection (use your example-style loop)
        # Previous setting retrieval: use original detection-space boxes (no bbox remap).
        # If you previously used a bbox scaling/remap approach, revert by toggling this.
        self._USE_PREVIOUS_BBOX_MAPPING = getattr(self, "_USE_PREVIOUS_BBOX_MAPPING", False)

        found = False

        result = None
        conf = 0.0
        color = (0, 255, 0)

        bbox_colors = [
            (164, 120, 87),
            (68, 148, 228),
            (93, 97, 209),
            (178, 182, 133),
            (88, 159, 106),
            (96, 202, 231),
            (159, 124, 168),
            (169, 162, 241),
            (98, 118, 150),
            (172, 176, 184),
        ]

        # Troubleshooting knobs:
        # - Lower threshold temporarily to confirm the model is producing detections.
        # Debugging: your report showed 0 detections, so we temporarily lower threshold.
        min_thresh = 0.05


        # Light debug (doesn't require new UI elements)
        # These help distinguish: camera/frames vs model inference vs threshold filtering.
        debug_best = None
        debug_det_count = 0


        # Preprocess: letterbox/resize to a stable inference resolution.
        # Ultralytics YOLO models expect a certain input size; passing raw camera frames can hurt detection.
        if self.yolo_model is not None:
            try:
                # Determine expected image size from the model if available.
                model_imgsz = None
                try:
                    model_imgsz = getattr(self.yolo_model, "model", None)
                    if model_imgsz is not None:
                        # common: model.model.args or model.args.imgsz
                        model_imgsz = getattr(getattr(model_imgsz, "args", None), "imgsz", None)
                except Exception:
                    model_imgsz = None

                # Fallback: use 640 if we can't infer.
                if model_imgsz is None:
                    target = 640
                elif isinstance(model_imgsz, (list, tuple)):
                    target = int(model_imgsz[0])
                else:
                    target = int(model_imgsz)

                # Letterbox while keeping aspect ratio.
                def _letterbox(im, new_shape=640, color=(114, 114, 114)):
                    import numpy as _np
                    h, w = im.shape[:2]
                    if isinstance(new_shape, (list, tuple)):
                        new_h, new_w = new_shape
                        new_shape = (new_h, new_w)
                    else:
                        new_shape = (new_shape, new_shape)
                    shape = im.shape[:2]  # current shape [h, w]
                    r = min(new_shape[0] / shape[0], new_shape[1] / shape[1])
                    new_unpad = (int(round(shape[1] * r)), int(round(shape[0] * r)))
                    dw = new_shape[1] - new_unpad[0]
                    dh = new_shape[0] - new_unpad[1]
                    dw /= 2
                    dh /= 2

                    if (w, h) != new_unpad:
                        im = cv2.resize(im, new_unpad, interpolation=cv2.INTER_LINEAR)

                    top = int(round(dh - 0.1))
                    bottom = int(round(dh + 0.1))
                    left = int(round(dw - 0.1))
                    right = int(round(dw + 0.1))

                    im = cv2.copyMakeBorder(im, top, bottom, left, right, cv2.BORDER_CONSTANT, value=color)
                    return im

                prep = _letterbox(frame, new_shape=target)

                # Use the same preprocessing style as yolo_detect.py: run model on a normal BGR frame.
                # Since our `prep` is already letterboxed/resized, keep it consistent.
                results = self.yolo_model(prep, verbose=False)

            except Exception as e:
                self.ui.lblDetection.setText(f"Detection : YOLO INFER ERROR ({e})")
                results = None


            if results and len(results) > 0:
                detections = results[0].boxes
                if detections is not None and len(detections) > 0:
                    labels_map = getattr(self.yolo_model, "names", {})

                    best_conf = -1.0
                    best_result = None
                    best_color = (0, 255, 0)

                    for i in range(len(detections)):
                        det = detections[i]

                        cls_id = int(det.cls.item())
                        class_name = labels_map.get(cls_id, str(cls_id))
                        det_conf = float(det.conf.item())

                        if det_conf <= min_thresh:
                            continue

                        # bbox coords
                        xyxy_tensor = det.xyxy.cpu()
                        xyxy = xyxy_tensor.numpy().squeeze()
                        xmin, ymin, xmax, ymax = xyxy.astype(int)

                        bbox_color = bbox_colors[cls_id % len(bbox_colors)]

                        # map model class -> domain label
                        # Your training mapping: class 0 = Mature, class 1 = Young
                        if cls_id == 1:
                            domain_result = "YOUNG COCONUT"
                        elif cls_id == 0:
                            domain_result = "MATURE COCONUT"
                        else:
                            domain_result = class_name.upper()


                        # update best for pipeline trigger
                        if det_conf > best_conf:
                            best_conf = det_conf
                            best_result = domain_result
                            best_color = bbox_color

                        # draw like sample code
                        label = f"{domain_result}: {int(det_conf * 100)}%"
                        labelSize, baseLine = cv2.getTextSize(
                            label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
                        )
                        label_ymin = max(ymin, labelSize[1] + 10)
                        cv2.rectangle(
                            display,
                            (xmin, label_ymin - labelSize[1] - 10),
                            (xmin + labelSize[0], label_ymin + baseLine - 10),
                            bbox_color,
                            cv2.FILLED,
                        )
                        cv2.putText(
                            display,
                            label,
                            (xmin, label_ymin - 7),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.5,
                            (0, 0, 0),
                            1,
                        )

                        # bbox (apply vertical correction to counter the observed downward offset)
                        ymin_corr = max(0, ymin - y_offset_px)
                        ymax_corr = max(0, ymax - y_offset_px)
                        cv2.rectangle(display, (xmin, ymin_corr), (xmax, ymax_corr), bbox_color, 2)



                    if best_result is not None:
                        found = True
                        result = best_result
                        conf = best_conf
                        color = best_color
                        self.ui.lblDetection.setText("Detection : SUCCESS")


        if found and result:
            # Trigger automatic pipeline once per detected coconut
            if self.automatic_running and not self._auto_detected_once:
                self._auto_detected_once = True
                self._continuous_queue_armed = False
                self.ui.lblResult.setText(f"Result : {result}")
                if hasattr(self.ui, "lblCameraDetection"):
                    self.ui.lblCameraDetection.setText(f"Detected: {result}")
                if hasattr(self.ui, "lblCameraProcess"):
                    self.ui.lblCameraProcess.setText(
                        "Process: ACCEPT/REJECT -> SHRED -> DISPENSE -> MIX -> PRESS"
                    )

                if result == "MATURE COCONUT":
                    self._auto_start_acceptance()
                elif result == "YOUNG COCONUT":
                    self._auto_start_rejection()
                else:
                    self._auto_fail(
                        f"unsupported coconut classification: {result}"
                    )
                return

            if (
                self.automatic_running
                and self._auto_detected_once
                and self.ui.checkContinuousMode.isChecked()
                and self._continuous_queue_armed
                and self._queued_coconut_result is None
                and result in {"MATURE COCONUT", "YOUNG COCONUT"}
            ):
                self._queued_coconut_result = result
                self._continuous_queue_armed = False


            # Manual: update result (no actuation), but only once per coconut detection
            if self.manual_scanning_running and not self._manual_detected_once:
                if self.automatic_running:
                    # Safety: do not allow manual classification to trigger while auto running.
                    pass
                else:
                    self._manual_detected_once = True
                    self.ui.lblResult.setText(f"Result : {result}")
        else:
            if (
                self.automatic_running
                and self._auto_detected_once
                and self.ui.checkContinuousMode.isChecked()
            ):
                self._continuous_queue_armed = True
            if not (self.automatic_running and self._auto_detected_once):
                self.ui.lblDetection.setText("Detection : NO COCONUT")
                self.ui.lblResult.setText("Result : NONE")
            # keep relay line; Arduino thread owns it
            if hasattr(self.ui, "lblGreen"):
                self.ui.lblGreen.setText("Green Area : 0%")



        rgb = cv2.cvtColor(display, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        bytes_per_line = ch * w

        qt_image = QImage(
            rgb.data,
            w,
            h,
            bytes_per_line,
            QImage.Format.Format_RGB888,
        )

        pixmap = QPixmap.fromImage(qt_image)

        # Render using the same KeepAspectRatio letterboxing math we used for bbox mapping.
        target_size = self.ui.cameraLabel.size()
        scaled_pixmap = pixmap.scaled(
            target_size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.ui.cameraLabel.setPixmap(scaled_pixmap)




    ############################################################
    # ----------------- Automatic process pipeline -----------------
    def _auto_send_relay(self, relay: str, value: int) -> bool:
        try:
            self.arduino.send_relay(relay, value)
        except Exception as e:
            self._auto_fail(f"{relay} relay command failed: {e}")
            return False
        return True

    def _auto_send_stepper(self, direction: int) -> bool:
        try:
            self.arduino.send_stepper(direction)
        except Exception as e:
            self._auto_fail(f"conveyor stepper command failed: {e}")
            return False
        return True

    def _auto_fail(self, message: str):
        self.automatic_running = False
        self._auto_detected_once = False
        self._queued_coconut_result = None
        self._continuous_queue_armed = False
        self._auto_selecting_color = False
        self._clear_auto_timer()
        self._stop_remaining_timer("Remaining time: Stopped")
        try:
            self.arduino.stop_all()
        except Exception as e:
            message += f"; stop-all failed: {e}"
        self.stop_camera()
        self.ui.lblDetection.setText(f"Detection : AUTO ERROR: {message}")
        self.ui.lblResult.setText("Result : AUTO ERROR")

    def _auto_stop_all(self) -> bool:
        if not self.automatic_running:
            return False
        try:
            if (
                self.ui.checkContinuousConveyor.isChecked()
                or self.ui.checkContinuousMode.isChecked()
            ):
                for relay in (
                    "shredder",
                    "pump1",
                    "pump2",
                    "servo_door",
                    "solenoid",
                    "stove",
                    "mixer",
                    "fan",
                ):
                    self.arduino.send_relay(relay, 0)
                self.arduino.send_stepper(0)
            else:
                self.arduino.stop_all()
        except Exception as e:
            self._auto_fail(f"stop-all failed: {e}")
            return False
        return True

    def _auto_start_rejection(self):
        if not self.automatic_running:
            return
        self._start_remaining_timer(
            self.AUT_REJECT_CONVEYOR_SEC + self.AUT_REJECT_SERVO_SEC
        )
        self.ui.lblDetection.setText("Detection : YOUNG COCONUT - CONVEYING TO REJECT")
        if self._auto_send_relay("conveyor", 1):
            self._schedule_next(
                self.AUT_REJECT_CONVEYOR_SEC,
                self._auto_open_reject_door,
            )

    def _auto_open_reject_door(self):
        if not self.automatic_running or not self._auto_stop_all():
            return
        self.ui.lblDetection.setText("Detection : REJECTING YOUNG COCONUT")
        if self._auto_send_relay("servo_door", 1):
            self._schedule_next(
                self.AUT_REJECT_SERVO_SEC,
                self._auto_finish_rejection,
            )

    def _auto_finish_rejection(self):
        if not self.automatic_running or not self._auto_stop_all():
            return
        self.ui.lblDetection.setText("Detection : YOUNG COCONUT REJECTED")
        self.ui.lblResult.setText("Result : YOUNG COCONUT - REJECTED")
        if self.ui.checkContinuousMode.isChecked():
            self._continue_continuous_automatic_mode()
        else:
            self._auto_detected_once = False
            self._queued_coconut_result = None
            self._continuous_queue_armed = False
            self._stop_remaining_timer("Remaining time: Waiting for coconut")

    def _continue_continuous_automatic_mode(self):
        queued_result = self._queued_coconut_result
        self._queued_coconut_result = None
        self._continuous_queue_armed = False

        if queued_result is None:
            self._auto_step = 0
            self._auto_detected_once = False
            self.ui.lblDetection.setText(
                "Detection : CONTINUOUS MODE - WAITING FOR COCONUT"
            )
            self._stop_remaining_timer("Remaining time: Waiting for coconut")
            return

        self._auto_detected_once = True
        self.ui.lblResult.setText(f"Result : {queued_result}")
        if queued_result == "MATURE COCONUT":
            self._auto_start_acceptance()
        else:
            self._auto_start_rejection()

    def _auto_start_acceptance(self):
        if not self.automatic_running:
            return
        total_seconds = (
            max(self.AUT_ACCEPT_CONVEYOR_SEC, self.AUT_ACCEPT_SERVO_SEC)
            + self.AUT_PROCESS_PAUSE_SEC * 4
            + self.AUT_SHREDDER_SEC
            + self.AUT_PUMP_SEC
            + self.AUT_MIXER_SEC
            + self.AUT_STEPPER_SEC
            + self.AUT_PRESS_SEC
            + self.AUT_STEPPER_SEC
            + max(self.AUT_HEATING_SEC, self.AUT_CUTTING_SEC)
            + self.AUT_STEPPER_SEC
            + self.AUT_FAN_SEC
            + self.AUT_STEPPER_SEC
        )
        self._start_remaining_timer(total_seconds)
        self.ui.lblDetection.setText("Detection : ACCEPTING MATURE COCONUT")
        if not self._auto_send_relay("servo_door", 1):
            return
        if self._auto_send_relay("conveyor", 1):
            self._schedule_next(
                min(self.AUT_ACCEPT_CONVEYOR_SEC, self.AUT_ACCEPT_SERVO_SEC),
                self._auto_finish_first_acceptance_stage,
            )

    def _auto_finish_first_acceptance_stage(self):
        if not self.automatic_running:
            return
        if self.AUT_ACCEPT_SERVO_SEC < self.AUT_ACCEPT_CONVEYOR_SEC:
            if not self._auto_send_relay("servo_door", 0):
                return
            self.ui.lblDetection.setText("Detection : CONVEYING ACCEPTED COCONUT")
            self._schedule_next(
                self.AUT_ACCEPT_CONVEYOR_SEC - self.AUT_ACCEPT_SERVO_SEC,
                self._auto_after_acceptance_conveyor,
            )
        elif self.AUT_ACCEPT_CONVEYOR_SEC < self.AUT_ACCEPT_SERVO_SEC:
            if not self.ui.checkContinuousConveyor.isChecked():
                if not self._auto_send_relay("conveyor", 0):
                    return
            self.ui.lblDetection.setText("Detection : ACCEPTING COCONUT")
            self._schedule_next(
                self.AUT_ACCEPT_SERVO_SEC - self.AUT_ACCEPT_CONVEYOR_SEC,
                self._auto_after_acceptance_conveyor,
            )
        else:
            self._auto_after_acceptance_conveyor()

    def _auto_after_acceptance_conveyor(self):
        if not self.automatic_running or not self._auto_stop_all():
            return
        self.ui.lblDetection.setText("Detection : ACCEPTED - SETTLING")
        self._schedule_next(
            self.AUT_PROCESS_PAUSE_SEC,
            self._auto_start_shredder,
        )

    def _auto_start_shredder(self):
        if not self.automatic_running or not self._auto_stop_all():
            return
        self._auto_step = 1
        self.ui.lblDetection.setText("Detection : SHREDDING")
        if self._auto_send_relay("shredder", 1):
            self._schedule_next(self.AUT_SHREDDER_SEC, self._auto_start_pump)

    def _auto_start_pump(self):
        if not self.automatic_running or not self._auto_stop_all():
            return
        relay = "pump1" if self.selected_color == "brown" else "pump2"
        self._auto_step = 2
        self.ui.lblDetection.setText(f"Detection : PUMPING {self.selected_color.upper()}")
        if self._auto_send_relay(relay, 1):
            self._schedule_next(self.AUT_PUMP_SEC, self._auto_start_mixer)

    def _auto_start_mixer(self):
        if not self.automatic_running or not self._auto_stop_all():
            return
        self._auto_step = 3
        self.ui.lblDetection.setText("Detection : MIXING")
        if self._auto_send_relay("mixer", 1):
            self._schedule_next(self.AUT_MIXER_SEC, self._auto_start_stepper_before_press)

    def _auto_run_stepper(self, label: str, next_callback):
        if not self.automatic_running or not self._auto_stop_all():
            return
        self._auto_step += 1
        self.ui.lblDetection.setText(f"Detection : {label}")
        if self._auto_send_stepper(1):
            self._schedule_next(self.AUT_STEPPER_SEC, next_callback)

    def _auto_start_stepper_before_press(self):
        self._auto_run_stepper("STEPPER TO PRESS", self._auto_pause_before_press)

    def _auto_pause_before_press(self):
        if not self.automatic_running or not self._auto_stop_all():
            return
        self.ui.lblDetection.setText("Detection : PAUSE BEFORE PRESS")
        self._schedule_next(self.AUT_PROCESS_PAUSE_SEC, self._auto_start_press)

    def _auto_start_press(self):
        if not self.automatic_running or not self._auto_stop_all():
            return
        self.ui.lblDetection.setText("Detection : PRESSING")
        if self._auto_send_relay("solenoid", 1):
            self._schedule_next(self.AUT_PRESS_SEC, self._auto_start_stepper_after_press)

    def _auto_start_stepper_after_press(self):
        self._auto_run_stepper("STEPPER AFTER PRESS", self._auto_pause_before_heating)

    def _auto_pause_before_heating(self):
        if not self.automatic_running or not self._auto_stop_all():
            return
        self.ui.lblDetection.setText("Detection : PAUSE BEFORE HEATING")
        self._schedule_next(
            self.AUT_PROCESS_PAUSE_SEC,
            self._auto_start_heating_press,
        )

    def _auto_start_heating_press(self):
        if not self.automatic_running or not self._auto_stop_all():
            return
        self._auto_heating_seconds = self.AUT_HEATING_SEC
        self._auto_cutting_seconds = self.AUT_CUTTING_SEC
        self.ui.lblDetection.setText("Detection : HEATING + CUTTING")
        if not self._auto_send_relay("solenoid", 1):
            return
        if self._auto_send_relay("stove", 1):
            self._schedule_next(
                min(self._auto_heating_seconds, self._auto_cutting_seconds),
                self._auto_finish_first_heating_cutting_stage,
            )

    def _auto_finish_first_heating_cutting_stage(self):
        if not self.automatic_running:
            return
        if self._auto_heating_seconds < self._auto_cutting_seconds:
            if not self._auto_send_relay("stove", 0):
                return
            self.ui.lblDetection.setText("Detection : CUTTING")
            self._schedule_next(
                self._auto_cutting_seconds - self._auto_heating_seconds,
                self._auto_finish_heating_cutting,
            )
        elif self._auto_cutting_seconds < self._auto_heating_seconds:
            if not self._auto_send_relay("solenoid", 0):
                return
            self.ui.lblDetection.setText("Detection : HEATING")
            self._schedule_next(
                self._auto_heating_seconds - self._auto_cutting_seconds,
                self._auto_finish_heating_cutting,
            )
        elif self._auto_stop_all():
            self._auto_after_heating_cutting()

    def _auto_finish_heating_cutting(self):
        if not self.automatic_running or not self._auto_stop_all():
            return
        self._auto_after_heating_cutting()

    def _auto_after_heating_cutting(self):
        if not self.automatic_running:
            return
        self.ui.lblDetection.setText("Detection : PAUSE AFTER HEATING")
        self._schedule_next(
            self.AUT_PROCESS_PAUSE_SEC,
            self._auto_start_stepper_to_fan,
        )

    def _auto_start_stepper_to_fan(self):
        self._auto_run_stepper("STEPPER TO FAN", self._auto_start_fan)

    def _auto_start_fan(self):
        if not self.automatic_running or not self._auto_stop_all():
            return
        self._auto_step += 1
        self.ui.lblDetection.setText("Detection : FAN")
        if self._auto_send_relay("fan", 1):
            self._schedule_next(self.AUT_FAN_SEC, self._auto_start_final_stepper)

    def _auto_start_final_stepper(self):
        self._auto_run_stepper("FINAL STEPPER", self._auto_finish)

    def _auto_finish(self):
        if not self.automatic_running:
            return
        continuous_mode = self.ui.checkContinuousMode.isChecked()
        if continuous_mode:
            if not self._auto_stop_all():
                return
        else:
            try:
                self.arduino.stop_all()
            except Exception as e:
                self._auto_fail(f"stop-all failed: {e}")
                return
        self._auto_step = 8
        self._clear_auto_timer()
        self.ui.stack.setCurrentIndex(1)
        if continuous_mode:
            self._continue_continuous_automatic_mode()
            return

        self.automatic_running = False
        self._auto_detected_once = False
        self._queued_coconut_result = None
        self._continuous_queue_armed = False
        self._stop_remaining_timer("Remaining time: 00:00")
        if not self.ui.checkCameraPreviewAfterAccept.isChecked():
            self.stop_camera()
        self.ui.lblDetection.setText("Detection : PROCESS FINISHED")
        self.ui.lblResult.setText("Result : PROCESS FINISHED")
        if hasattr(self.ui, "lblStatus"):
            self.ui.lblStatus.setText("Status: PROCESS FINISHED")


    ############################################################
    def closeEvent(self, event):
        self.timer.stop()
        self._remaining_timer.stop()
        self._clear_auto_timer()
        self._stop_running_processes()
        self.machine_settings.sync()

        if self.cap is not None:
            self.cap.release()

        try:
            if hasattr(self, "arduino") and self.arduino:
                self.arduino.stop_all()
        except Exception as e:
            QMessageBox.warning(
                self,
                "Shutdown warning",
                f"Could not send the stop-all command before closing: {e}",
            )

        try:
            if hasattr(self, "arduino") and self.arduino:
                self.arduino.disconnect()
        except Exception:
            pass

        cv2.destroyAllWindows()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
