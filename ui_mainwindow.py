from PyQt6 import QtCore, QtGui, QtWidgets


class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        MainWindow.setObjectName("MainWindow")
        MainWindow.resize(1280, 720)

        self.centralwidget = QtWidgets.QWidget(parent=MainWindow)
        self.centralwidget.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )

        # Root layout (main content plus version label)
        self.rootLayout = QtWidgets.QVBoxLayout(self.centralwidget)
        self.rootLayout.setContentsMargins(16, 16, 16, 16)
        self.rootLayout.setSpacing(18)

        self.contentLayout = QtWidgets.QHBoxLayout()
        self.contentLayout.setContentsMargins(0, 0, 0, 0)
        self.contentLayout.setSpacing(18)

        # Left side (camera + status widgets)
        self.leftFrame = QtWidgets.QWidget(self.centralwidget)
        self.leftLayout = QtWidgets.QVBoxLayout(self.leftFrame)
        self.leftLayout.setContentsMargins(0, 0, 0, 0)
        self.leftLayout.setSpacing(14)

        # Right side (information box)
        self.infoFrame = QtWidgets.QWidget(self.centralwidget)
        self.infoLayout = QtWidgets.QVBoxLayout(self.infoFrame)
        self.infoLayout.setContentsMargins(0, 0, 0, 0)
        self.infoLayout.setSpacing(14)

        # Shared stacked widget (Screen 0..3)

        self.stack = QtWidgets.QStackedWidget(parent=self.centralwidget)
        self.stack.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )

        # Shared camera/status area (must remain visible in Manual mode too)
        self.sharedTopFrame = QtWidgets.QWidget(self.centralwidget)
        sharedTopLayout = QtWidgets.QVBoxLayout(self.sharedTopFrame)

        self.cameraLabel = QtWidgets.QLabel()
        self.cameraLabel.setMinimumHeight(390)
        self.cameraLabel.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding,
        )
        self.cameraLabel.setStyleSheet(
            """
            QLabel{
                background-color:black;
                color:white;
                border:2px solid gray;
            }
            """
        )
        self.cameraLabel.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.cameraLabel.setText("LIVE CAMERA FEED")
        sharedTopLayout.addWidget(self.cameraLabel)

        self.statusGroup = QtWidgets.QGroupBox("Detection Status")
        self.statusLayout = QtWidgets.QVBoxLayout()

        self.lblDetection = QtWidgets.QLabel("Detection : WAITING")
        self.lblResult = QtWidgets.QLabel("Result : NONE")
        self.lblStatus = QtWidgets.QLabel("Status: —")
        self.lblRemaining = QtWidgets.QLabel("Remaining time: —")
        self.lblRelays = QtWidgets.QLabel("Relays : —")
        for label in (
            self.lblDetection,
            self.lblResult,
            self.lblStatus,
            self.lblRemaining,
            self.lblRelays,
        ):
            label.setWordWrap(True)

        statusFont = QtGui.QFont()
        statusFont.setPointSize(14)
        self.lblDetection.setFont(statusFont)
        self.lblResult.setFont(statusFont)
        self.lblStatus.setFont(statusFont)
        self.lblRemaining.setFont(statusFont)

        self.statusLayout.addWidget(self.lblDetection)
        self.statusLayout.addWidget(self.lblResult)
        self.statusLayout.addWidget(self.lblStatus)
        self.statusLayout.addWidget(self.lblRemaining)

        relayFont = QtGui.QFont()
        relayFont.setPointSize(13)
        relayFont.setBold(True)
        self.lblRelays.setFont(relayFont)
        self.lblRelays.setStyleSheet(
            "background-color: rgba(0,0,0,0); color: #2c3e50;"
        )
        self.statusLayout.addWidget(self.lblRelays)

        self.statusGroup.setLayout(self.statusLayout)

        sharedTopLayout.addWidget(self.statusGroup)

        # Put camera/status (left) and navigation pages (right) into the stack area.
        # The cameraLabel + statusGroup should stay visible; navigation pages overlay below stack.
        # For this project, keep existing behavior: stack sits on the right of the camera feed.
        self.contentLayout.addWidget(self.sharedTopFrame)
        self.contentLayout.addWidget(self.stack)
        self.rootLayout.addLayout(self.contentLayout)

        self.versionLabel = QtWidgets.QLabel("0.12.4.2 Beta")
        versionFont = QtGui.QFont()
        versionFont.setPointSize(9)
        self.versionLabel.setFont(versionFont)
        self.versionLabel.setStyleSheet("color: #7f8c8d;")
        self.versionLabel.setAlignment(
            QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
        )
        self.rootLayout.addWidget(self.versionLabel)


        # ==================================================
        # SCREEN 0: COLOR SELECTION (US SIZE 7)
        # ==================================================
        btnFont = QtGui.QFont()
        btnFont.setPointSize(16)
        btnFont.setBold(True)

        self.pageColor = QtWidgets.QWidget()
        pageColorLayout = QtWidgets.QVBoxLayout(self.pageColor)

        self.titleLabel = QtWidgets.QLabel(
            "Automated Coco Peat Extraction System for Eco-Friendly Sole Production"
        )
        titleFont = QtGui.QFont()
        titleFont.setPointSize(22)
        titleFont.setBold(True)
        self.titleLabel.setFont(titleFont)
        self.titleLabel.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.titleLabel.setWordWrap(True)
        pageColorLayout.addWidget(self.titleLabel)

        self.sizeLabel = QtWidgets.QLabel("US Size: 7")
        self.sizeLabel.setFont(btnFont)
        self.sizeLabel.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        pageColorLayout.addWidget(self.sizeLabel)

        self.colorTitle = QtWidgets.QLabel("Select Color")
        colorTitleFont = QtGui.QFont()
        colorTitleFont.setPointSize(18)
        colorTitleFont.setBold(True)
        self.colorTitle.setFont(colorTitleFont)
        self.colorTitle.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        pageColorLayout.addWidget(self.colorTitle)

        self.btnColorBrown = QtWidgets.QPushButton("Brown")
        self.btnColorBlack = QtWidgets.QPushButton("Black")
        for b in (self.btnColorBrown, self.btnColorBlack):
            b.setMinimumHeight(84)
            b.setFont(btnFont)

        colorButtonsLayout = QtWidgets.QHBoxLayout()
        colorButtonsLayout.addWidget(self.btnColorBrown)
        colorButtonsLayout.addWidget(self.btnColorBlack)
        pageColorLayout.addLayout(colorButtonsLayout)

        self.btnColorBack = QtWidgets.QPushButton("Go Back")
        self.btnColorBack.setMinimumHeight(76)
        self.btnColorBack.setFont(btnFont)
        pageColorLayout.addWidget(self.btnColorBack)

        pageColorLayout.addStretch(1)
        self.stack.addWidget(self.pageColor)

        # ==================================================
        # SCREEN 1: MAIN SCREEN (buttons only; camera/status is shared above)
        # ==================================================
        self.pageMain = QtWidgets.QWidget()
        pageMainLayout = QtWidgets.QVBoxLayout(self.pageMain)

        # Main buttons
        self.mainButtonLayout = QtWidgets.QGridLayout()

        self.btnAutomatic = QtWidgets.QPushButton("Automatic")
        self.btnManual = QtWidgets.QPushButton("Manual")
        self.btnSettings = QtWidgets.QPushButton("Machine Settings")
        self.btnEmergencyStop = QtWidgets.QPushButton("Emergency Stop")

        # Emergency stop styling (red background, white text)
        self.btnEmergencyStop.setMinimumHeight(76)
        self.btnEmergencyStop.setFont(btnFont)
        self.btnEmergencyStop.setStyleSheet(
            "background-color: #e74c3c; color: white; font-weight: bold;"
        )

        for b in (self.btnAutomatic, self.btnManual, self.btnSettings):
            b.setMinimumHeight(76)
            b.setFont(btnFont)

        self.lblPhysicalEmergencyStopNotice = QtWidgets.QLabel(
            "Physical emergency-stop button (Arduino D4) stops all processes. "
            "Release it before pressing Reset."
        )
        self.lblPhysicalEmergencyStopNotice.setWordWrap(True)
        self.lblPhysicalEmergencyStopNotice.setAlignment(
            QtCore.Qt.AlignmentFlag.AlignCenter
        )
        self.lblPhysicalEmergencyStopNotice.setStyleSheet(
            "color: #a93226; font-weight: bold;"
        )

        self.btnReset = QtWidgets.QPushButton("reset")
        self.btnReset.setMinimumHeight(76)
        self.btnReset.setFont(btnFont)

        self.btnMainCloseApplication = QtWidgets.QPushButton("Close Application")
        self.btnMainCloseApplication.setMinimumHeight(76)
        self.btnMainCloseApplication.setFont(btnFont)
        self.btnMainCloseApplication.setStyleSheet(
            "background-color: #e74c3c; color: white; font-weight: bold;"
        )

        self.mainButtonLayout.addWidget(self.btnAutomatic, 0, 0)
        self.mainButtonLayout.addWidget(self.btnManual, 0, 1)
        self.mainButtonLayout.addWidget(self.btnSettings, 1, 0)
        self.mainButtonLayout.addWidget(self.btnEmergencyStop, 1, 1)
        pageMainLayout.addLayout(self.mainButtonLayout)
        pageMainLayout.addWidget(self.lblPhysicalEmergencyStopNotice)

        # Reset button row
        self.resetButtonLayout = QtWidgets.QHBoxLayout()
        self.resetButtonLayout.addStretch(1)
        self.resetButtonLayout.addWidget(self.btnReset)
        self.resetButtonLayout.addStretch(1)
        self.resetButtonLayout.addWidget(self.btnMainCloseApplication)
        pageMainLayout.addLayout(self.resetButtonLayout)

        self.stack.addWidget(self.pageMain)

        # ==================================================
        # SCREEN 2: MANUAL SCREEN
        # ==================================================
        self.pageManual = QtWidgets.QWidget()
        pageManualLayout = QtWidgets.QVBoxLayout(self.pageManual)

        manualTitle = QtWidgets.QLabel("Manual Control")
        manualTitleFont = QtGui.QFont()
        manualTitleFont.setPointSize(16)
        manualTitleFont.setBold(True)
        manualTitle.setFont(manualTitleFont)
        manualTitle.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        pageManualLayout.addWidget(manualTitle)

        manualGrid = QtWidgets.QGridLayout()
        manualGrid.setHorizontalSpacing(12)
        manualGrid.setVerticalSpacing(12)

        self.btnScanCoconut = QtWidgets.QPushButton("Scan Coconut")
        self.btnConveyor = QtWidgets.QPushButton("Conveyor")
        self.btnServoDoor = QtWidgets.QPushButton("Servo door")
        self.btnDispenseBrown = QtWidgets.QPushButton("Dispense Brown")
        self.btnDispenseBlack = QtWidgets.QPushButton("Dispense Black")
        self.btnShred = QtWidgets.QPushButton("Shred")
        self.btnSolenoid = QtWidgets.QPushButton("5/2 Solenoid")
        self.btnStove = QtWidgets.QPushButton("Stove")
        self.btnMixer = QtWidgets.QPushButton("Mixer")
        self.btnStepperCW = QtWidgets.QPushButton("Stepper CW")
        self.btnStepperCCW = QtWidgets.QPushButton("Stepper CCW")
        self.btnFan = QtWidgets.QPushButton("Fan")
        self.btnStopAll = QtWidgets.QPushButton("Stop all")
        self.btnGoBack = QtWidgets.QPushButton("Go back")

        for b in (
            self.btnScanCoconut,
            self.btnConveyor,
            self.btnServoDoor,
            self.btnDispenseBrown,
            self.btnDispenseBlack,
            self.btnShred,
            self.btnSolenoid,
            self.btnStove,
            self.btnMixer,
            self.btnStepperCW,
            self.btnStepperCCW,
            self.btnFan,
            self.btnStopAll,
            self.btnGoBack,
        ):
            b.setMinimumHeight(50)
            b.setFont(btnFont)

        # Manual mode: divide into 2 columns
        # Keep related controls together on the same row.
        manualGrid.addWidget(self.btnScanCoconut, 0, 0)
        manualGrid.addWidget(self.btnConveyor, 0, 1)
        manualGrid.addWidget(self.btnDispenseBrown, 1, 0)
        manualGrid.addWidget(self.btnDispenseBlack, 1, 1)
        manualGrid.addWidget(self.btnShred, 2, 0)
        manualGrid.addWidget(self.btnStove, 2, 1)
        manualGrid.addWidget(self.btnServoDoor, 3, 0)
        manualGrid.addWidget(self.btnSolenoid, 3, 1)
        manualGrid.addWidget(self.btnMixer, 4, 0)
        manualGrid.addWidget(self.btnFan, 4, 1)
        manualGrid.addWidget(self.btnStepperCW, 5, 0)
        manualGrid.addWidget(self.btnStepperCCW, 5, 1)

        pageManualLayout.addLayout(manualGrid)
        pageManualLayout.addStretch(1)

        manualNavigationLayout = QtWidgets.QHBoxLayout()
        manualNavigationLayout.addWidget(self.btnStopAll)
        manualNavigationLayout.addWidget(self.btnGoBack)
        pageManualLayout.addLayout(manualNavigationLayout)

        self.stack.addWidget(self.pageManual)

        # ==================================================
        # SCREEN 3: MACHINE SETTINGS
        # ==================================================
        self.pageSettings = QtWidgets.QWidget()
        pageSettingsLayout = QtWidgets.QVBoxLayout(self.pageSettings)
        pageSettingsLayout.setContentsMargins(12, 12, 12, 12)
        pageSettingsLayout.setSpacing(8)

        settingsTitle = QtWidgets.QLabel("Machine Settings")
        settingsTitle.setFont(titleFont)
        settingsTitle.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        pageSettingsLayout.addWidget(settingsTitle)

        settingsDescription = QtWidgets.QLabel(
            "Times are in seconds. Changes are saved automatically."
        )
        settingsDescription.setFont(btnFont)
        settingsDescription.setWordWrap(True)
        pageSettingsLayout.addWidget(settingsDescription)

        self.checkContinuousConveyor = QtWidgets.QCheckBox(
            "Conveyor between steps"
        )
        self.checkContinuousConveyor.setMinimumHeight(40)
        settingsCheckFont = QtGui.QFont(btnFont)
        settingsCheckFont.setPointSize(13)
        self.checkContinuousConveyor.setFont(settingsCheckFont)
        self.checkContinuousMode = QtWidgets.QCheckBox(
            "Continuous mode"
        )
        self.checkContinuousMode.setMinimumHeight(40)
        self.checkContinuousMode.setFont(settingsCheckFont)
        self.checkContinuousMode.setToolTip(
            "Keep the conveyor moving, scan while processing, and queue one "
            "coconut for after the current cycle. Servo actions keep their set times."
        )
        self.checkCameraPreviewAfterAccept = QtWidgets.QCheckBox(
            "Camera preview after acceptance"
        )
        self.checkCameraPreviewAfterAccept.setMinimumHeight(40)
        self.checkCameraPreviewAfterAccept.setFont(settingsCheckFont)
        self.checkCameraPreviewAfterAccept.setToolTip(
            "Keep the live camera preview after an accepted automatic cycle ends."
        )

        self.machineSettingInputs = {}

        def add_setting_fields(definitions, columns=2):
            grid = QtWidgets.QGridLayout()
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(2)
            settingLabelFont = QtGui.QFont(btnFont)
            settingLabelFont.setPointSize(13)
            for index, (key, label_text, default) in enumerate(definitions):
                row, column = divmod(index, columns)
                field = QtWidgets.QWidget()
                fieldLayout = QtWidgets.QHBoxLayout(field)
                fieldLayout.setContentsMargins(0, 0, 0, 0)
                fieldLayout.setSpacing(8)

                label = QtWidgets.QLabel(label_text)
                label.setFont(settingLabelFont)
                label.setWordWrap(True)
                fieldLayout.addWidget(label, 1)

                spinBox = QtWidgets.QSpinBox()
                spinBox.setRange(1, 3600)
                spinBox.setValue(default)
                spinBox.setSuffix(" s")
                spinBox.setMinimumHeight(52)
                spinBox.setMinimumWidth(112)
                spinBox.setFont(btnFont)
                fieldLayout.addWidget(spinBox)

                self.machineSettingInputs[key] = spinBox
                grid.addWidget(field, row, column)
            return grid

        processGroupsLayout = QtWidgets.QHBoxLayout()
        processGroupsLayout.setSpacing(12)

        self.acceptanceSettingsGroup = QtWidgets.QGroupBox("Accepting coconut")
        acceptanceLayout = QtWidgets.QVBoxLayout(self.acceptanceSettingsGroup)
        acceptanceLayout.setContentsMargins(10, 14, 10, 10)
        acceptanceLayout.addWidget(self.checkContinuousConveyor)
        acceptanceLayout.addWidget(self.checkContinuousMode)
        acceptanceLayout.addWidget(self.checkCameraPreviewAfterAccept)
        acceptanceDefinitions = (
            ("accept_conveyor", "Accept conveyor", 7),
            ("accept_servo", "Accept servo door", 2),
            ("process_pause", "Pause between processes", 2),
            ("shredder", "Shredder", 10),
            ("pump", "Dispensing pump", 10),
            ("mixer", "Mixer", 30),
            ("stepper", "Stepper conveyor", 5),
            ("press", "Pressing", 10),
            ("cutting", "Cutting", 15),
            ("heating", "Heating", 30),
            ("fan", "Fan", 60),
        )
        acceptanceLayout.addLayout(add_setting_fields(acceptanceDefinitions))
        acceptanceLayout.addStretch(1)

        self.rejectionSettingsGroup = QtWidgets.QGroupBox("Rejecting coconut")
        rejectionLayout = QtWidgets.QVBoxLayout(self.rejectionSettingsGroup)
        rejectionLayout.setContentsMargins(10, 14, 10, 10)
        rejectionDefinitions = (
            ("reject_conveyor", "Rejection conveyor", 2),
            ("reject_servo", "Rejection servo door", 2),
        )
        rejectionLayout.addLayout(add_setting_fields(rejectionDefinitions, columns=1))
        rejectionLayout.addStretch(1)

        processGroupsLayout.addWidget(self.acceptanceSettingsGroup, 3)
        processGroupsLayout.addWidget(self.rejectionSettingsGroup, 2)
        pageSettingsLayout.addLayout(processGroupsLayout, 1)
        pageSettingsLayout.addStretch(1)

        settingsNavigationLayout = QtWidgets.QHBoxLayout()
        self.btnSettingsBack = QtWidgets.QPushButton("Back")
        self.btnSettingsBack.setMinimumHeight(76)
        self.btnSettingsBack.setFont(btnFont)
        self.btnCloseApplication = QtWidgets.QPushButton("Close Application")
        self.btnCloseApplication.setMinimumHeight(76)
        self.btnCloseApplication.setFont(btnFont)
        self.btnCloseApplication.setStyleSheet(
            "background-color: #e74c3c; color: white; font-weight: bold;"
        )
        settingsNavigationLayout.addWidget(self.btnSettingsBack)
        settingsNavigationLayout.addWidget(self.btnCloseApplication)
        pageSettingsLayout.addLayout(settingsNavigationLayout)
        self.stack.addWidget(self.pageSettings)

        # Default page
        self.stack.setCurrentIndex(1)

        MainWindow.setCentralWidget(self.centralwidget)
        self.retranslateUi(MainWindow)
        QtCore.QMetaObject.connectSlotsByName(MainWindow)

    def retranslateUi(self, MainWindow):
        MainWindow.setWindowTitle(
            "Automated Coco Peat Extraction System"
        )


if __name__ == "__main__":
    import sys

    app = QtWidgets.QApplication(sys.argv)

    MainWindow = QtWidgets.QMainWindow()

    ui = Ui_MainWindow()
    ui.setupUi(MainWindow)

    MainWindow.show()

    sys.exit(app.exec())
