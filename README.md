# Automated-Coconut-Peat-Extraction-for-Eco-Friendly-Slipper-Production
Automated coconut peat processing machine for eco-friendly slipper production, featuring coconut maturity detection, husk shredding, binder dispensing, mixing, heating, pressing, and cutting.

This GitHub page is solely for project code management.

**A College Thesis by**

_Jayvee M. Gumban_

_Zaira Mhel R. Lopez_

_John Karl Eisen Miranda_

_Kyle Joey P. Villanueva_


**Required files to run MainCode.py**
 - MainCode.py — the main application.
 - ui_mainwindow.py — contains the generated PyQt6 interface imported directly by MainCode.py.
 - arduino_serial.py — handles Arduino serial communication and is imported directly.
 - my_model.pt — required for YOLO coconut detection.
 - my_model.pt is not required merely to open the application because its loading is wrapped in an exception handler. However, detection will not work without it.

**Required Python packages**
 - PyQt6
 - opencv-python (cv2)
 - numpy
 - pyserial (serial)
 - ultralytics — needed for YOLO detection
 - PyTorch dependencies used by Ultralytics

**Optional files/folders**
 - mainwindow.ui — Qt Designer source. It is not used by MainCode.py; ui_mainwindow.py is used instead.
 - camera_calibration_and_enhance.py — standalone camera calibration/enhancement utility.
 - arduino_project.ino — Arduino firmware source, not needed by the Python application.
 - Coconut Images — sample/training images; MainCode.py does not reference them.
 - my_model/train — training results and metrics.
 - yolo_detect.py — standalone YOLO test script.
 - TODO.md — notes only.
 - .venv — local Python environment. It is optional if the required packages are installed in another Python environment.
 - pycache — generated Python cache files.
