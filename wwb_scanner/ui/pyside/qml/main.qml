// Copyright (c) 2019 Matthew Reid. Changed since 2026-11-04 by IharBild and contributors, see CHANGELOG.md.
// SPDX-License-Identifier: GPL-2.0-only
import QtQuick 2.0
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import WwbCompat 1.0
import GraphUtils 1.0
import ScanTools 1.0
import StatusTools 1.0

ApplicationWindow {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: window
    // macOS has no family "monospace": Qt warns about it while the window loads.
    // V23.2: Qt 6 says "macos" here (Qt 5 said "osx"); the first CI run on a Mac showed the warning
    readonly property string monoFont: (Qt.platform.os === 'macos' || Qt.platform.os === 'osx') ? 'Menlo' : 'monospace'
    // 15.12.2026: not shown from the start. ``visible: true`` showed an empty 800x600 window in the top left
    // corner for about a second (white, "not responding"), and only then the saved place was restored.
    // Component.onCompleted puts back the place and the state first and shows the window after that.
    // ``visible`` is not set here on purpose: setting it and ``visibility`` (restorePlacement) makes Qt warn
    // "Conflicting properties", and a QML window is hidden until shown anyway.
    // 16.12.2026: the owner's video showed the window white over the whole screen for about 1.2 s before the first
    // frame (Windows paints it white until Direct3D has drawn once). It is shown transparent and made
    // opaque by the first drawn frame; the timer is a safety net, so the window can never stay invisible.
    // Only on the real Windows window: other platforms (the offscreen one of the tests, some Wayland setups)
    // do not support window opacity and would warn at every start.
    opacity: (Qt.platform.os === 'windows' && Qt.platform.pluginName === 'windows') ? 0 : 1
    Connections {
        target: window
        function onFrameSwapped() { if (window.opacity < 1) window.opacity = 1; }
    }
    Timer { interval: 3000; running: true; onTriggered: if (window.opacity < 1) window.opacity = 1 }
    // V23.1: the version after the name ("wwb_scanner V23.1"); an uninstalled
    // copy has no version and shows the name alone
    // (the version of an uninstalled copy is one space, see set_app_version)
    title: Qt.application.version.trim() ? Qt.application.name + ' ' + Qt.application.version
                                         : Qt.application.name

    // 16.12.2026 (owner, video): dragged small, the window overlapped its texts and hid parts of the toolbar and
    // the graph. Below this size the layout has no room, so the window can not be made smaller.
    minimumWidth: 960
    minimumHeight: 600
    width: 1100
    height: 680

    // Where the window stands, and whether it is maximized. 08.12.2026: the size and the place were stored
    // together with the state, so a window closed MAXIMIZED came back as an ordinary window of the size of
    // the screen, 8 px above it (y = -8): the top of the title bar was cut off and the text sat too high.
    // Now only the ordinary place is stored (never while maximized), the state is stored apart, and a
    // stored place is pulled back into the screen. A new category: the old values are not read.
    WwbSettings {
        id: placement
        objectName: 'windowPlacement'
        category: 'Window placement'
        property bool saved: false
        property int normalX: 0
        property int normalY: 0
        property int normalWidth: 800
        property int normalHeight: 600
        property bool maximized: false
    }
    // the place `p` {x, y, width, height} inside the area `a` {x, y, width, height}: never larger than the
    // area, never with the title bar above or the corner beyond its edges
    function fitPlacement(p, a) {
        var w = Math.min(Math.max(p.width, 960), a.width);
        var h = Math.min(Math.max(p.height, 600), a.height);
        var x = Math.min(Math.max(p.x, a.x), a.x + a.width - w);
        var y = Math.min(Math.max(p.y, a.y), a.y + a.height - h);
        return {x: x, y: y, width: w, height: h};
    }
    Timer {
        id: placementTimer
        interval: 400
        onTriggered: {
            placement.maximized = window.visibility === Window.Maximized;
            if (window.visibility === Window.Windowed) {
                placement.normalX = window.x; placement.normalY = window.y
                placement.normalWidth = window.width; placement.normalHeight = window.height
                placement.saved = true
            }
        }
    }
    onXChanged: placementTimer.restart()
    onYChanged: placementTimer.restart()
    onWidthChanged: placementTimer.restart()
    onHeightChanged: placementTimer.restart()
    onVisibilityChanged: placementTimer.restart()
    // puts back the saved place and state, then shows the window (it is not visible before, see ``visible``)
    function restorePlacement() {
        applyPlacement();
        if (!window.visible)
            window.show();
    }
    function applyPlacement() {
        if (!placement.saved)
            return;
        var r = fitPlacement({x: placement.normalX, y: placement.normalY,
                              width: placement.normalWidth, height: placement.normalHeight},
                             {x: Screen.virtualX, y: Screen.virtualY,
                              width: Screen.desktopAvailableWidth, height: Screen.desktopAvailableHeight});
        window.x = r.x; window.y = r.y; window.width = r.width; window.height = r.height;
        if (placement.maximized)
            window.visibility = Window.Maximized;
    }

    // Window theme (View > Theme). Dark: flat, low-contrast greys and one
    // accent colour, in the spirit of Smaart / Open Sound Meter.
    WwbSettings {
        id: uiSettings
        category: 'User Interface'
        // A NEW PROPERTY GOES LAST, here and in every other Settings block (F-3): Qt writes the block while it is
        // still reading it, so everything declared after a key the INI does not have yet returns to its default
        property bool darkWindow: true
        // V20.3: marks of V20.2 on the graph (View menu)
        property bool showLossBands: true
        property bool showImageMarks: true
        property bool showProductMarks: true    // V21.2
        property int passes: 1                  // max hold: scans in a row
        property bool showHiddenSpurMarks: false
        property bool highlightSelected: true
        property bool showIntermittentMarks: false   // V23.6 item 3: off by default
        property bool showMarksLegend: false    // V23.6 (UX-4): View > Legend of marks
    }
    // V23.1: language of the window (View > Language)
    Language { id: language; objectName: 'language' }
    property bool darkUi: uiSettings.darkWindow
    property color accent: tokens.accent
    Theme { id: tokens; dark: window.darkUi }
    // Ctrl+Shift+G: the 8 px grid over the window, off by default
    GridOverlay { id: layoutGrid; objectName: 'layoutGrid'; parent: Overlay.overlay; anchors.fill: parent; z: 1000 }
    RuleText { id: ruleText }

    color: palette.window
    palette.window: tokens.panel
    palette.windowText: darkUi ? "#dee3e8" : "#171c20"
    palette.base: tokens.bg
    palette.alternateBase: darkUi ? "#171c20" : "#f5faff"
    palette.text: tokens.text
    palette.placeholderText: tokens.muted        // the hint of an empty field was unreadable
    palette.button: tokens.raised
    palette.buttonText: darkUi ? "#dee3e8" : "#171c20"
    palette.brightText: "#ffffff"
    palette.highlight: accent
    palette.highlightedText: darkUi ? "#0a0f12" : "#ffffff"
    palette.light: darkUi ? "#252b2e" : "#ffffff"
    palette.midlight: darkUi ? "#1b2024" : "#e4e9ee"
    palette.mid: darkUi ? "#303539" : "#b4bec6"
    palette.dark: darkUi ? "#0a0f12" : "#9aa5ad"
    palette.shadow: "#000000"
    palette.link: accent
    palette.toolTipBase: darkUi ? "#252b2e" : "#ffffdc"
    palette.toolTipText: darkUi ? "#dee3e8" : "#000000"

    // The top bar of the mockups: the menu, and the receiver at the right edge. The name and the
    // version of the mockup are not repeated here: the title bar shows them (owner, 16.12.2026).
    // The chip stands on the background of the menu bar; the padding keeps the menu list off the
    // chip (a list would catch its clicks).
    menuBar: MenuBar {
        id: mainMenu
        leftPadding: 4                  // with the 8 px of an item the first word starts on the margin
        rightPadding: topChip.width + 32
        topPadding: 5; bottomPadding: 6
        spacing: 4
        // the menu buttons of the mockup: 24 high, 8 px inside, a gap of 4
        delegate: MenuBarItem { topPadding: 4; bottomPadding: 5; leftPadding: 8; rightPadding: 8 }
        background: Rectangle {
            implicitHeight: tokens.topBar
            color: tokens.bg
            Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: tokens.line }
            // the receiver, its rate and gain (in the unit of that receiver) are always in view
            ReceiverChip {
                id: topChip
                busy: scanControls.scanRunning
                anchors { right: parent.right; rightMargin: tokens.margin; verticalCenter: parent.verticalCenter }
                darkUi: window.darkUi
                name: device_config.device ? device_config.device.text : ''
                rateKhz: device_config.scanSampleRate
                // language: asked again after a change (the unit is dB or дБ)
                gain: (language.code, scanner.gainText(device_config.scanGain, device_config.airspy ? 'airspy' : 'rtlsdr'))
                onClicked: device_config.open()
            }
        }
        FitMenu {
            title: qsTr("&File")
            Action {
                text: qsTr("&Import")
                shortcut: "Ctrl+I"
                onTriggered: importDialog.open()
            }
            Action {
                text: qsTr("&Export")
                shortcut: "Ctrl+E"
                onTriggered: window.askExport()
            }
            MenuSeparator { }
            Action {
                text: qsTr("Save s&ession...")
                shortcut: "Ctrl+S"
                onTriggered: window.askSessionSave()
            }
            Action {
                text: qsTr("Open se&ssion...")
                shortcut: "Ctrl+O"
                onTriggered: sessionOpenDialog.open()
            }
            MenuSeparator { }
            Action {
                text: qsTr("&Device Settings")
                shortcut: "Ctrl+D"
                onTriggered: device_config.open()
            }
            Action {
                text: qsTr("S&can Settings")
                shortcut: "Ctrl+,"
                onTriggered: scanControlsDialog.open()
            }
            MenuSeparator { }
            Action {
                objectName: 'quitAction'
                text: qsTr("&Quit")
                onTriggered: window.close()       // as the close button: Qt.quit() could leave the process hanging
            }
        }
        FitMenu {
            title: qsTr("&Bands")
            Action {
                text: qsTr("&Systems and country...")
                shortcut: "Ctrl+B"
                onTriggered: bandsDialog.open()
            }
            Action {
                text: qsTr("Scan &one range again")
                enabled: scanConfig.scanRanges !== ''
                onTriggered: scanConfig.scanRanges = ''
            }
            MenuSeparator { }
            Action {
                text: qsTr("My &frequencies...")
                onTriggered: ownDialog.open()
            }
            Action {
                text: qsTr("Free &ranges...")
                onTriggered: freeDialog.open()
            }
        }
        FitMenu {
            title: qsTr("&View")
            // on the graph | marks | tools | the look of the window (audit of the windows, D12)
            Action {
                text: qsTr("&Regulation strip") + (bandSettings.country ? ' (' + bandSettings.country + ')' : '')
                shortcut: "Ctrl+1"
                checkable: true
                checked: bandSettings.showRegulation
                onTriggered: bandSettings.showRegulation = checked
            }
            Action {
                text: qsTr("Hi&ghlight the selected scan")
                checkable: true
                checked: uiSettings.highlightSelected
                onTriggered: uiSettings.highlightSelected = checked
            }
            MenuSeparator {}
            Action {
                text: qsTr("&Lost sensitivity bands")
                checkable: true
                checked: uiSettings.showLossBands
                onTriggered: uiSettings.showLossBands = checked
            }
            Action {
                text: qsTr("&Image marks")
                checkable: true
                checked: uiSettings.showImageMarks
                onTriggered: uiSettings.showImageMarks = checked
            }
            Action {
                text: qsTr("&Dongle product marks")
                checkable: true
                checked: uiSettings.showProductMarks
                onTriggered: uiSettings.showProductMarks = checked
            }
            Action {
                text: qsTr("&Intermittent signal marks")
                checkable: true
                checked: uiSettings.showIntermittentMarks
                onTriggered: uiSettings.showIntermittentMarks = checked
            }
            Action {
                text: qsTr("Marks of &hidden spurs")
                shortcut: "Ctrl+2"
                checkable: true
                checked: uiSettings.showHiddenSpurMarks
                onTriggered: uiSettings.showHiddenSpurMarks = checked
            }
            Action {
                // 27.12.2026: was in the Theme window
                text: qsTr("Marks of spurs that were &kept")
                checkable: true
                checked: themeSelect.showSpurs
                onTriggered: themeSelect.showSpurs = checked
            }
            Action {
                text: qsTr("Legend of &marks")
                checkable: true
                checked: uiSettings.showMarksLegend
                onTriggered: uiSettings.showMarksLegend = checked
            }
            MenuSeparator {}
            Action {
                text: qsTr("&Peak table")
                shortcut: "P"
                onTriggered: peakDialog.opened ? peakDialog.close() : peakDialog.open()
            }
            Action {
                text: qsTr("Narrow chec&k...")
                shortcut: "Ctrl+R"
                onTriggered: narrowDialog.opened ? narrowDialog.close() : narrowDialog.open()
            }
            Action {
                text: qsTr("&Watch frequencies...")
                shortcut: "Ctrl+L"
                onTriggered: watchDialog.opened ? watchDialog.close() : watchDialog.open()
            }
            Action {
                text: qsTr("Chan&ges since a scan...")
                shortcut: "Ctrl+K"
                onTriggered: changesDialog.opened ? changesDialog.close() : changesDialog.open()
            }
            Action {
                text: qsTr("Clear &markers")
                shortcut: "Shift+M"
                onTriggered: chartWrapper.clearMarkers()
            }
            MenuSeparator {}
            Action {
                text: qsTr("&Theme")
                onTriggered: themeSelect.open()
            }
            // V23.1: the language applies at once; the names are English on purpose
            FitMenu {
                objectName: 'languageMenu'
                title: qsTr("&Language")
                Repeater {
                    model: language.languages
                    MenuItem {
                        text: modelData.name
                        checkable: true
                        checked: language.code === modelData.code
                        onTriggered: {
                            language.select(modelData.code);
                            // a click toggles the mark: the language that is chosen already lost it
                            checked = Qt.binding(function() { return language.code === modelData.code; });
                        }
                    }
                }
            }
            // V23.6 (UX-7): the size of the text; used after the next start
            FitMenu {
                objectName: 'textSizeMenu'
                title: qsTr("&Text size")
                Repeater {
                    model: [{key: 'normal', name: qsTr("Normal")}, {key: 'large', name: qsTr("Large")},
                            {key: 'larger', name: qsTr("Larger")}]
                    MenuItem {
                        objectName: 'textSize_' + modelData.key
                        text: modelData.name
                        checkable: true
                        checked: tsz.pending === modelData.key
                        onTriggered: {
                            tsz.select(modelData.key);
                            checked = Qt.binding(function() { return tsz.pending === modelData.key; });
                            if (tsz.pending !== tsz.key)
                                textSizeNote.open();
                        }
                    }
                }
            }
        }
        // 06.12.2026: the manuals are in the program, in the language of the window
        FitMenu {
            title: qsTr("&Help")
            Action {
                text: qsTr("Quick start")
                shortcut: "F1"
                onTriggered: manualDialog.show('quick-start')
            }
            Action {
                text: qsTr("How and what we measure")
                onTriggered: manualDialog.show('measurement')
            }
            Action {
                text: qsTr("About WWB Scanner")
                onTriggered: aboutDialog.open()
            }
        }
    }

    // Hot keys that are not in a menu: the scan and the view of the graph
    Action { shortcut: "F5"; onTriggered: scanControls.toggleScan() }
    // UX-3: Ctrl+F shows the free ranges (the threshold and the green bands); again: hides them
    Action {
        id: freeShortcut
        shortcut: "Ctrl+F"
        onTriggered: {
            if (freeDialog.shown) {
                freeDialog.close();
                freeDialog.hideThreshold();
            } else {
                freeDialog.open();
            }
        }
    }
    // V23.6 (UX-2): keys of the cursor and the markers, while the mouse is over the plot
    Action { objectName: 'markerKey'; shortcut: "M"; enabled: chartWrapper.cursorKeys; onTriggered: chartWrapper.addMarker() }
    Action { shortcut: "Left"; enabled: chartWrapper.cursorKeys; onTriggered: chartWrapper.stepCursor(-1, 1) }
    Action { shortcut: "Right"; enabled: chartWrapper.cursorKeys; onTriggered: chartWrapper.stepCursor(1, 1) }
    Action { shortcut: "Shift+Left"; enabled: chartWrapper.cursorKeys; onTriggered: chartWrapper.stepCursor(-1, 10) }
    Action { shortcut: "Shift+Right"; enabled: chartWrapper.cursorKeys; onTriggered: chartWrapper.stepCursor(1, 10) }
    Action { shortcut: "N"; enabled: chartWrapper.cursorKeys; onTriggered: chartWrapper.jumpPeak(1) }
    Action { shortcut: "Shift+N"; enabled: chartWrapper.cursorKeys; onTriggered: chartWrapper.jumpPeak(-1) }
    Action { shortcut: "Ctrl+="; onTriggered: chartWrapper.zoomIn() }
    Action { shortcut: "Ctrl++"; onTriggered: chartWrapper.zoomIn() }
    Action { shortcut: "Ctrl+-"; onTriggered: chartWrapper.zoomOut() }
    Action { shortcut: "Ctrl+Left"; onTriggered: chartWrapper.scrollViewLeft() }
    Action { shortcut: "Ctrl+Right"; onTriggered: chartWrapper.scrollViewRight() }
    Action { shortcut: "Ctrl+0"; onTriggered: chartWrapper.resetView() }
    // the layout grid is a tool for the design check: a hot key only, no menu item
    Action { shortcut: "Ctrl+Shift+G"; onTriggered: layoutGrid.visible = !layoutGrid.visible }

    header: ToolBar {
        implicitHeight: tokens.bar
        // the tool bar of the mockups: the "low" surface and a line under it
        background: Rectangle {
            color: tokens.card
            Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: tokens.line }
        }
        leftPadding: 0; rightPadding: 0; topPadding: 0; bottomPadding: 0   // the grid starts at the window edge
        ScanControls {
            id: scanControls
            objectName: 'scanControls'
            anchors.fill: parent
            uiLanguage: language.code
            gainDb: device_config.airspy ? -1 : Number(device_config.scanGain)
            receiverMaxMHz: device_config.airspy ? 1700 : 1766

            config: scanConfig
            progress: scanner.progress
            phase: scanner.phase
            onOpenBands: bandsDialog.open()
            showRules: bandSettings.showRegulation
            showSpurs: uiSettings.showHiddenSpurMarks
            onRulesToggled: function(on) { bandSettings.showRegulation = on }
            onSpursToggled: function(on) { uiSettings.showHiddenSpurMarks = on }
            passes: scanner.passes
            passNow: scanner.passNow
            onPassesChosen: function(count) { uiSettings.passes = count }
            onOpenDevice: device_config.open()
            onOpenSettings: scanControlsDialog.open()
            onExportScan: window.askExport()
            canExport: !!chartWrapper.activeSpectrum
            onScannerState: function(state) {
                if (state) {
                    // a receiver plugged in or swapped after the program started
                    device_config.refreshDevices();
                    usbDriver.check();
                    scanner.start();
                    // V20.8: no graph for a scan that did not start
                    if (scanner.running)
                        chartWrapper.newLiveScan(scanner);
                } else {
                    scanner.stop();
                }
            }
        }
    }

    footer: ToolBar {
        // the status bar of the mockup: one line (a longer message is cut and shown whole in the tip)
        implicitHeight: tokens.statusBar
        background: Rectangle {
            color: tokens.bg
            Rectangle { anchors { left: parent.left; right: parent.right; top: parent.top } height: 1; color: tokens.line }
        }
        leftPadding: 0; rightPadding: 0; topPadding: 0; bottomPadding: 0
        RowLayout {
            anchors.fill: parent

            Label { textFormat: Text.PlainText
                visible: false          // shown beside the cursor
                text: chartWrapper.mouseDataPoint.x > 0
                      ? chartWrapper.mouseDataPoint.x.toFixed(3) + ' MHz'
                      : '--- MHz'
                Layout.preferredWidth: 110
                Layout.leftMargin: 16
                font.pointSize: tsz.pt(9)
                font.family: window.monoFont
                verticalAlignment: Text.AlignVCenter
                horizontalAlignment: Qt.AlignLeft
            }

            Label { textFormat: Text.PlainText
                visible: false          // shown beside the cursor
                text: chartWrapper.mouseDataPoint.x > 0
                      ? chartWrapper.mouseDataPoint.y.toFixed(1) + ' dBFS/Hz'
                      : '--- dBFS/Hz'
                objectName: 'levelReadout'
                Layout.preferredWidth: contentWidth
                font.pointSize: tsz.pt(9)
                font.family: window.monoFont
                color: window.accent
                verticalAlignment: Text.AlignVCenter
                horizontalAlignment: Qt.AlignLeft
            }

            // V21.0 (audit A5, step 1): what the number is
            InfoTip {
                objectName: 'levelUnitTip'
                Layout.leftMargin: tokens.margin
                text: qsTr("The level is the spectral density relative to the dongle's full scale (dBFS/Hz) at the current gain. It is NOT dBm: ") +
                      (device_config.airspy ?
                       qsTr("the reading of the same microphone depends on the gain index. ") :
                       qsTr("the same microphone reads about 34 dB higher at 33.8 dB gain than at 0 dB. ")) +
                      qsTr("A narrow carrier reads about 46 dB below its power in dBFS (25 kHz points, Hann window). Compare a level only with the floor of the same scan. The exported files hold the same numbers; WWB shows them as dBm. A scan opened from a file of another device keeps the levels of that device.")
            }

            Item { Layout.preferredWidth: 12 }

            // V18: rule of the chosen country at the cursor
            Label { textFormat: Text.PlainText
                id: regLabel
                property var r: {
                    var rr = chartWrapper.regRegions, f = chartWrapper.mouseDataPoint.x;
                    if (!(f > 0) || !rr) return ({});
                    for (var i = 0; i < rr.length; i++)
                        if (f >= rr[i].lo && f < rr[i].hi) return rr[i];
                    return ({});
                }
                visible: false
                text: r.label !== undefined ? bandSettings.country + ': ' + r.label : ''
                color: r.color ? r.color : palette.windowText
                font.pointSize: tsz.pt(9)
                ToolTip.visible: regMouse.containsMouse && visible
                ToolTip.text: visible ? r.lo.toFixed(1) + '-' + r.hi.toFixed(1) + ' ' + qsTr("MHz") + ': ' + r.label
                                        + (r.note ? '\n' + r.note : '') : ''
                MouseArea { id: regMouse; anchors.fill: parent; hoverEnabled: true }
            }
            Item { Layout.preferredWidth: 12 }

            // a long report of a scan is behind a button, not cut at two lines
            ToolButton {
                id: reportButton
                objectName: 'reportButton'
                // 27.12.2026: a warning has the button too; its beginning stays in sight next to it
                readonly property bool wanted: (statusHub.level == 'info' || statusHub.level == 'warning') && statusHub.text.length > 100
                readonly property bool alone: wanted && statusHub.level == 'info'
                visible: wanted
                Layout.preferredHeight: tokens.ctl
                text: qsTr("Full scan report")
                font.pointSize: tsz.pt(9)
                onClicked: window.showReport()
            }
            Item { Layout.fillWidth: true; visible: reportButton.alone }

            // V16: last warning / error / info of the scanner (click clears)
            Label { textFormat: Text.PlainText
                id: statusLine
                objectName: 'statusLine'
                visible: !reportButton.alone
                Layout.fillWidth: true
                Layout.rightMargin: tokens.margin
                text: statusHub.text
                elide: Text.ElideRight
                maximumLineCount: 1             // the status bar of the mockup is one line; the whole text is in the tip
                font.pointSize: tsz.pt(9)
                color: statusHub.level == 'error' ? tokens.error
                     : statusHub.level == 'warning' ? tokens.warning : palette.windowText
                verticalAlignment: Text.AlignVCenter
                ToolTip.visible: statusMouse.containsMouse && text.length > 0
                ToolTip.text: (text + '\n' + qsTr("Click for the whole message")).replace(/</g, '\u2039')
                MouseArea {
                    id: statusMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: if (statusHub.text.length > 0) window.showReport()
                }
            }

            // the keys that work (Stitch mockups: the hints stand at the right of the status bar)
            Label { textFormat: Text.PlainText
                objectName: 'keyHints'
                Layout.rightMargin: tokens.margin
                text: tokens.keys(qsTr("F5: Start/Stop \u00b7 Ctrl +/\u2212: Zoom \u00b7 Ctrl+0: Reset view"))
                color: tokens.muted
                font.family: tokens.mono
                font.pointSize: tsz.pt(9)
                elide: Text.ElideLeft
                Layout.maximumWidth: window.width * 0.48       // the Russian text in the smallest window
            }

        }
    }

    // one banner for an error of the program (receiver, export, ...), above the graph, not over it
    ErrorBanner {
        id: errorBanner
        anchors { left: parent.left; right: parent.right; top: parent.top }
        darkUi: window.darkUi
        level: statusHub.level
        text: statusHub.text
        kind: statusHub.kind
        onOpenDevice: device_config.open()
        onLookAgain: { device_config.refreshDevices(); usbDriver.check() }
        driverMissing: usbDriver.needed && !usbDriver.busy && !scanControls.scanRunning
        onInstallDriver: driverDialog.open()
        onExportAgain: window.askExport()
        onShowDetails: window.showReport()
    }

    StackView {
        anchors { left: parent.left; right: parent.right; top: errorBanner.bottom; bottom: parent.bottom }
        Graph {
            id: chartWrapper
            anchors.fill: parent
            darkUi: window.darkUi
            accent: window.accent
            tvPlan: themeSelect.tvPlan
            showSpurs: themeSelect.showSpurs
            showHiddenSpurs: uiSettings.showHiddenSpurMarks
            highlightSelected: uiSettings.highlightSelected
            uiLanguage: language.code
            receiverName: device_config.device ? device_config.device.text : ''
            onOpenDevice: device_config.open()
            onLookForDevice: { device_config.refreshDevices(); usbDriver.check() }
            driverMissing: usbDriver.needed && !usbDriver.busy
            onInstallDriver: driverDialog.open()
            onOpenBands: bandsDialog.open()
            onOpenSettings: scanControlsDialog.open()
            onStartScan: scanControls.pressStart()
            onOpenSession: sessionOpenDialog.open()
            onImportScan: importDialog.open()
            onQuickStart: manualDialog.show('quick-start')
            showRegulation: bandSettings.showRegulation
            country: bandSettings.country
            plannedRange: [scanControls.startFreq, scanControls.endFreq]
            scanRunning: scanControls.scanRunning
            scanProgress: scanner.progress
            scanNote: scanControls.stateText
            onRulesToggled: function(on) { bandSettings.showRegulation = on }
            onSpursToggled: function(on) { uiSettings.showHiddenSpurMarks = on }
            showLossBands: uiSettings.showLossBands
            showImageMarks: uiSettings.showImageMarks
            showProductMarks: uiSettings.showProductMarks
            showIntermittentMarks: uiSettings.showIntermittentMarks
            showLegend: uiSettings.showMarksLegend
            regRegions: bandsData.regions(bandSettings.country)
            ownFrequencies: scanAids ? scanAids.ownFrequencies(bandSettings.own) : []
            showThreshold: !!freeDialog && freeDialog.shown
            thresholdLevel: freeDialog ? freeDialog.threshold : 0
            thresholdFreeMhz: freeDialog ? freeDialog.freeMhz : -1
            freeSpans: freeDialog && freeDialog.shown ? freeDialog.spans : []
            noRuleSpans: freeDialog && freeDialog.shown ? freeDialog.noRuleSpans : []
            onOpenFreeRanges: freeDialog.open()
            onHideThreshold: freeDialog.hideThreshold()
        }
    }

    ScanAids { id: scanAids }
    OwnFrequenciesDialog {
        id: ownDialog
        aids: scanAids
        settings: bandSettings
    }
    AppDialog {
        id: textSizeNote
        objectName: 'textSizeNote'
        title: qsTr("Text size")
        modal: true
        standardButtons: Dialog.Ok
        parent: Overlay.overlay
        anchors.centerIn: parent
        Label { textFormat: Text.PlainText; text: qsTr("The new text size is used after the program is restarted.") }
    }
    PeakTableDialog {
        id: peakDialog
        objectName: 'peakDialog'
        spectrumGraph: chartWrapper.activeSpectrum
        scanRunning: scanControls.scanRunning
        onMarkRequested: function(f, y) { chartWrapper.addMarkerAt(f, y) }
    }
    WatchDialog {
        id: watchDialog
        objectName: 'watchDialog'
        scanner: scanner
        aids: scanAids
        spectrumGraph: chartWrapper.activeSpectrum
        markers: chartWrapper.markers
        ownText: bandSettings.own
        scanRunning: scanControls.scanRunning
        onMarkRequested: function(f) { chartWrapper.placeCursor(f, 0) }
    }
    ChangesDialog {
        id: changesDialog
        objectName: 'changesDialog'
        aids: scanAids
        spectrumGraph: chartWrapper.activeSpectrum
        graphs: function() { return chartWrapper.spectrumGraphs; }
        scanCount: chartWrapper.scanCount
        scanRunning: scanControls.scanRunning
        onMarkRequested: function(f) { chartWrapper.placeCursor(f, 0) }
    }
    NarrowCheckDialog {
        id: narrowDialog
        objectName: 'narrowDialog'
        scanner: scanner
        spectrumGraph: chartWrapper.activeSpectrum
        markers: chartWrapper.markers
        scanRunning: scanControls.scanRunning
        onMarkRequested: function(f) { chartWrapper.placeCursor(f, 0) }
    }
    FreeRangesDialog {
        id: freeDialog
        reserveRight: chartWrapper.sidePanelWidth
        aids: scanAids
        settings: bandSettings
        spectrumGraph: chartWrapper.activeSpectrum
        scanRunning: scanControls.scanRunning
        uiLanguage: language.code
        onMarkRequested: function(lo, hi) { chartWrapper.goToRange(lo, hi) }
    }

    ImportDialog {
        id: importDialog
        onImportFile: function(fileName) {
            chartWrapper.loadFromFile(fileName);
        }
    }

    ExportDialog {
        id: exportDialog
        objectName: 'exportDialog'
        onGapsFound: function(target, gaps) {
            wsmGapConfirm.target = target;
            wsmGapConfirm.gaps = gaps;
            wsmGapConfirm.open();
        }
    }

    ExportFormatDialog {
        id: exportFormatDialog
        darkUi: window.darkUi
        onChosen: function(filter) { window.openExportFile(filter) }
    }

    ExportCheckDialog {
        id: exportCheckDialog
        summary: chartWrapper.scanSummary
        now: chartWrapper.now
        darkUi: window.darkUi
        onAccepted: {
            console.log('export: scan with remarks exported on request');
            window.openExport();
        }
    }

    // V23.2: a scan with gaps goes to WSM only after this question
    AppDialog {
        id: wsmGapConfirm
        objectName: 'wsmGapConfirm'
        property string target: ''
        property string gaps: ''
        title: qsTr("Export for WSM")
        modal: true
        anchors.centerIn: Overlay.overlay
        width: 540
        footer: ButtonBox {}
        standardButtons: Dialog.Ok | Dialog.Cancel
        Label { textFormat: Text.PlainText
            width: wsmGapConfirm.availableWidth
            wrapMode: Text.Wrap
            text: qsTr("This scan has no data in: %1 MHz.\n\nWSM has no mark for \"not scanned\". These ranges are written as OCCUPIED, and WSM treats everything outside the file as free, so it may place a microphone there. Scan the whole range you need before you coordinate in WSM.\n\nOK writes the file, Cancel does not.").replace('%1', wsmGapConfirm.gaps)
        }
        onAccepted: exportDialog.writeFile(wsmGapConfirm.target)
    }

    DeviceConfigPopup {
        id: device_config
        peer: scanControlsDialog
        // scanner.running has no signal a binding can follow: the bar keeps a copy
        busy: scanControls.scanRunning || scanner.scaleChecking || scanner.recheckRunning
    }

    ScanControlsDialog {
        id: scanControlsDialog
        objectName: 'scanControlsDialog'
        peer: device_config
        scanner: scanner
        config: scanConfig
        onGainSuggested: function(gain) { device_config.setGain(gain) }     // V20.6
    }

    ManualDialog {
        id: manualDialog
        lang: language
        dark: window.darkUi
    }

    AboutDialog { id: aboutDialog }

    ThemeSelectPopup {
        id: themeSelect
        darkWindow: uiSettings.darkWindow
        onDarkWindowChanged: uiSettings.darkWindow = darkWindow
    }

    ScanConfig {
        id: scanConfig
    }

    // V18: systems and country rules
    WwbSettings {
        id: bandSettings
        category: 'Bands'
        property string country: 'PL'
        property string selected: '[]'
        property bool showRegulation: true
        property string own: ''         // own frequencies, one per line
        property bool tvSynced: false   // a grid stored before the rule below follows the country once
        property string imSpacing: ''   // intermodulation spacings, JSON; '' = the program's own
        // the TV channel numbers follow the country ("Off" stays off)
        onCountryChanged: {
            if (themeSelect.tvPlan !== 'off')
                themeSelect.tvPlan = country === 'US' ? 'US' : 'EU';
        }
    }
    BandsData {
        id: bandsData
    }
    BandsDialog {
        id: bandsDialog
        bands: bandsData
        config: scanConfig
        settings: bandSettings
        passes: uiSettings.passes
        // the button says "Scan": after its own handler has set the ranges
        onAccepted: if (info.count > 0) Qt.callLater(scanControls.pressStart)
    }

    // the WinUSB driver of the dongle (wwb_scanner/usb_driver.py): nothing to see where it is not needed
    UsbDriver {
        id: usbDriver
        Component.onCompleted: check()
        onFinished: function(ok) { if (ok) device_config.refreshDevices() }
    }

    StatusHub {
        id: statusHub
        // an error is shown by the banner above the graph (it came as a modal window before: the graph
        // was hidden and the same error was told five times); a new error brings a dismissed banner back
        onMessage: function(level, text) {
            if (level == 'error')
                errorBanner.dismissed = false;
        }
    }

    function askExport() {
        // V20.4: the graph of a running scan holds only its first part
        if (window.exportOfRunningScan()) {
            exportUnfinishedDialog.open();
            return;
        }
        // UX research R1: remarks, gaps or an old scan are shown before the file dialog
        if (exportCheckDialog.needed) {
            exportCheckDialog.open();
            return;
        }
        window.openExport();
    }

    // the export has two steps: the format (ExportFormatDialog), then the file (the file dialog with that format)
    function openExport() {
        var graph = chartWrapper.activeSpectrum;
        exportFormatDialog.summary = graph ? graph.exportSummary() : ({});
        exportFormatDialog.scanHidden = !!graph && graph.graphVisible === false;
        exportFormatDialog.open();
    }

    function openExportFile(filter) {
        var graph = chartWrapper.activeSpectrum;
        exportDialog.chosenFilter = filter;
        exportDialog.levelOffset = exportFormatDialog.levelOffset;
        exportDialog.openFor(graph, graph && graph.spectrum ? scanAids.measuredAt(graph.spectrum) : 0);
    }

    // the status line holds two lines of it; here is all of it, and it stays
    function showReport() {
        reportText.text = statusHub.text + (statusHub.logFile ? '\n\n' + qsTr("Log: %1").arg(statusHub.logFile) : '');
        reportDialog.open();
    }

    AppDialog {
        id: reportDialog
        objectName: 'reportDialog'
        title: qsTr("Last message")
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(640, window.width - 40)
        height: Math.min(360, window.height - 80)
        ScrollView {
            anchors.fill: parent
            contentWidth: availableWidth
            TextArea {
                id: reportText
                objectName: 'reportText'
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
            }
        }
        footer: ButtonBox {
            Button {
                text: qsTr("Clear the status line")
                DialogButtonBox.buttonRole: DialogButtonBox.ResetRole
                onClicked: { statusHub.clear(); reportDialog.close(); }
            }
            Button {
                text: qsTr("Close")
                DialogButtonBox.buttonRole: DialogButtonBox.RejectRole
            }
        }
    }

    // V20.4: true when the selected graph is the scan that is still running
    function exportOfRunningScan() {
        var s = chartWrapper.activeSpectrum;
        return !!(s && s.scanner && s.scanner.running);
    }

    // V23.1: a session = the scans on the graph + venue + notes in one file
    // (wwb_scanner/session.py); the window only asks for the name and the notes
    SessionFiles {
        id: sessionFiles
        objectName: 'sessionFiles'
        onSaved: function(res) {
            if (!res.ok)
                window.sessionProblem(res.text);
        }
        onOpened: function(res) {
            window.showSession(res);
            if (res.ok) {
                sessionVenue.text = res.venue;      // the next save starts from this card
                sessionNotes.text = res.notes;
            } else {
                window.sessionProblem(res.text);
            }
        }
    }

    Popup {
        objectName: 'sessionBusy'
        modal: true
        closePolicy: Popup.NoAutoClose
        visible: sessionFiles.busy
        anchors.centerIn: Overlay.overlay
        padding: 20
        RowLayout {
            spacing: 12
            BusyIndicator { running: sessionFiles.busy }
            Label { textFormat: Text.PlainText; text: qsTr("Working with the session file...") }
        }
    }

    function sessionProblem(text) {
        errorText.text = text;
        if (!errorDialog.opened)
            errorDialog.open();
    }

    function askSessionSave() {
        if (chartWrapper.hasRunningScan()) {
            sessionProblem(qsTr("A scan is still running: wait until it ends, then save the session."));
            return;
        }
        var n = chartWrapper.sessionSpectra().length;
        if (n === 0) {
            sessionProblem(qsTr("There are no scans on the graph: scan or open some first."));
            return;
        }
        sessionSaveDialog.count = n;
        sessionSaveDialog.open();
    }

    // W-11: scans made now that are in no session and no file are not thrown away without a word
    property bool closeConfirmed: false
    onClosing: function(close) {
        if (sessionFiles.busy) {
            close.accepted = false;        // the file and the history are being written
            return;
        }
        if (closeConfirmed)
            return;
        var n = sessionFiles.unsavedCount(chartWrapper.sessionSpectra());
        if (n === 0)
            return;
        close.accepted = false;
        closeUnsavedDialog.count = n;
        closeUnsavedDialog.open();
    }
    function closeWithoutSaving() {
        closeConfirmed = true;
        window.close();
    }

    AppDialog {
        id: closeUnsavedDialog
        objectName: 'closeUnsavedDialog'
        property int count: 0
        title: qsTr("Scans not saved")
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(560, window.width - 40)
        // at once is not enough on Qt 6.11 (Python 3.11): the focus ends on another button
        onOpened: stayFocus.start()
        Timer { id: stayFocus; interval: 50; onTriggered: stayButton.forceActiveFocus() }
        footer: ButtonBox {
            Button {
                id: stayButton
                text: qsTr("Back")
                highlighted: true
                DialogButtonBox.buttonRole: DialogButtonBox.RejectRole
            }
            Button {
                text: qsTr("Close without saving")
                DialogButtonBox.buttonRole: DialogButtonBox.DestructiveRole
                onClicked: window.closeWithoutSaving()
            }
            Button {
                text: qsTr("Save session")
                DialogButtonBox.buttonRole: DialogButtonBox.ActionRole
                onClicked: { closeUnsavedDialog.close(); window.askSessionSave(); }
            }
        }
        Label { textFormat: Text.PlainText
            width: parent.width
            wrapMode: Text.Wrap
            text: qsTr("%1 scan(s) made now are in no session and no file. The window cannot open them again after it is closed.").arg(closeUnsavedDialog.count)
        }
    }

    function withSessionExtension(url) {
        var s = String(url);
        return s.toLowerCase().slice(-11) === '.wwbsession' ? s : s + '.wwbsession';
    }

    // returns {ok, text}; the window calls it from the file dialog
    function saveSessionTo(url, venue, notes) {
        var what = sessionToSave(url);
        return what.ok ? sessionFiles.save(what.spectra, venue, notes, what.target) : what;
    }
    // the file dialogs use these two (P-1): the window does not stand while the disk writes
    function saveSessionInBackground(url, venue, notes) {
        var what = sessionToSave(url);
        if (what.ok)
            sessionFiles.saveInBackground(what.spectra, venue, notes, what.target);
        else
            sessionProblem(what.text);
    }
    function openSessionInBackground(url) {
        sessionFiles.openInBackground(Qt.resolvedUrl(url));
    }
    function sessionToSave(url) {
        if (chartWrapper.hasRunningScan())
            return {'ok': false, 'text': qsTr("a scan is still running")};
        var spectra = chartWrapper.sessionSpectra();
        if (spectra.length === 0)
            return {'ok': false, 'text': qsTr("there are no scans on the graph")};
        var target = Qt.resolvedUrl(withSessionExtension(url));
        if (withSessionExtension(url) !== String(url))
            target = sessionFiles.unusedName(target);      // a file of that name is not replaced (W-8)
        return {'ok': true, 'spectra': spectra, 'target': target};
    }

    // returns {ok, text, venue, notes, eids}; shows the scans on the graph
    function openSessionFrom(url) {
        return showSession(sessionFiles.open(Qt.resolvedUrl(url)));
    }
    function showSession(res) {
        if (!res.ok)
            return res;
        chartWrapper.openFromHistory(res.eids);
        if (res.notes) {
            sessionNotesDialog.venue = res.venue;
            sessionNotesDialog.notes = res.notes;
            sessionNotesDialog.open();
        }
        return res;
    }

    AppDialog {
        id: sessionSaveDialog
        objectName: 'sessionSaveDialog'
        property int count: 0
        title: qsTr("Save session")
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(560, window.width - 40)
        footer: ButtonBox {}
        standardButtons: Dialog.Ok | Dialog.Cancel
        ColumnLayout {
            width: parent.width
            Label { textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: qsTr("The session holds the %1 scan(s) that are on the graph now.").arg(sessionSaveDialog.count)
            }
            Label { textFormat: Text.PlainText; text: qsTr("Venue") }
            TextField {
                id: sessionVenue
                objectName: 'sessionVenue'
                Layout.fillWidth: true
                selectByMouse: true
            }
            Label { textFormat: Text.PlainText; text: qsTr("Notes") }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: 110
                TextArea {
                    id: sessionNotes
                    wrapMode: TextEdit.Wrap
                    selectByMouse: true
                }
            }
        }
        onAccepted: sessionSaveFile.open()
    }

    WwbFileDialog {
        id: sessionSaveFile
        title: qsTr("Save session as")
        saveMode: true
        nameFilters: ['Measurement session (*.wwbsession)']
        property var folderSettings: WwbSettings {
            category: 'Folder Preferences'
            property alias sessionFolder: sessionSaveFile.folder
        }
        onAccepted: {
            window.saveSessionInBackground(sessionSaveFile.fileUrl, sessionVenue.text, sessionNotes.text);
            sessionSaveFile.close();
        }
        onRejected: sessionSaveFile.close()
    }

    WwbFileDialog {
        id: sessionOpenDialog
        title: qsTr("Open session")
        nameFilters: ['Measurement session (*.wwbsession)']
        property var folderSettings: WwbSettings {
            category: 'Folder Preferences'
            property alias sessionFolder: sessionOpenDialog.folder
        }
        onAccepted: {
            window.openSessionInBackground(sessionOpenDialog.fileUrl);
            sessionOpenDialog.close();
        }
        onRejected: sessionOpenDialog.close()
    }

    AppDialog {
        id: sessionNotesDialog
        property string venue: ''
        property string notes: ''
        title: venue ? qsTr("Session: %1").arg(venue) : qsTr("Session notes")
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(560, window.width - 40)
        footer: ButtonBox {}
        standardButtons: Dialog.Ok
        Label { textFormat: Text.PlainText
            width: parent.width
            wrapMode: Text.Wrap
            text: sessionNotesDialog.notes
        }
    }

    AppDialog {
        id: exportUnfinishedDialog
        objectName: 'exportUnfinishedDialog'
        title: qsTr("Scan not finished")
        onOpened: waitButton.forceActiveFocus()
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(560, window.width - 40)
        // buttons say what they do ("Yes / Cancel" did not)
        footer: ButtonBox {
            Button {
                id: waitButton
                text: qsTr("Wait")
                highlighted: true
                focus: true
                DialogButtonBox.buttonRole: DialogButtonBox.RejectRole
            }
            Button {
                text: qsTr("Export this part")
                DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole
            }
        }
        Label { textFormat: Text.PlainText
            width: parent.width
            wrapMode: Text.Wrap
            text: qsTr("The scan is still running: the file would hold only the part measured so far. Wait until the scan ends, or export this part anyway?")
        }
        onAccepted: {
            console.log('export: unfinished scan exported on request');
            window.openExport();
        }
    }

    // asked before Windows asks for administrator rights: what will change on the computer
    AppDialog {
        id: driverDialog
        objectName: 'driverDialog'
        title: qsTr("Install the dongle driver")
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(560, window.width - 40)
        footer: ButtonBox {
            Button {
                text: qsTr("Cancel")
                focus: true
                DialogButtonBox.buttonRole: DialogButtonBox.RejectRole
            }
            Button {
                objectName: 'driverInstall'
                text: qsTr("Install")
                highlighted: true
                DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole
            }
        }
        ColumnLayout {
            width: parent.width
            spacing: 10
            Label {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: qsTr("The program can install the WinUSB driver for the dongle now. Windows asks for administrator rights. This is needed once on each computer.")
            }
            Label {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: qsTr("What changes: the driver of the receiver interface of the dongle is replaced (TV programs will no longer see it), and a certificate made on this computer for this driver is added to the trusted certificates of Windows.")
            }
        }
        onAccepted: usbDriver.install()
    }

    AppDialog {
        id: errorDialog
        title: qsTr("Problem")
        modal: true
        anchors.centerIn: Overlay.overlay
        width: Math.min(560, window.width - 40)
        footer: ButtonBox {}
        standardButtons: Dialog.Ok
        Label { textFormat: Text.PlainText
            id: errorText
            width: parent.width
            wrapMode: Text.Wrap
        }
    }

    // V20.8: a fresh installation up to V20.7.3 started with 2048 kHz, gain
    // 0 dB, window 128, 8192 x 20 samples and overlap 0.5 - not what the fork
    // is tested with, and 30-37 dB less sensitive in UHF. Settings that are
    // still exactly those six values are replaced once by the tested ones;
    // anything the user has changed is left alone.
    WwbSettings {
        id: defaultsSettings
        category: 'Defaults'
        property int version: 0
        // V22.12 switched "Own gain per band" on once (the flag stays, it is no longer used)
        property bool bandGainOn2212: false
        // V23.2: off by default again; switched off once in settings saved by
        // an earlier version, a later "on" of the user stays
        property bool bandGainOff232: false
    }
    function disableBandGainOnce() {
        if (defaultsSettings.bandGainOff232)
            return false;
        defaultsSettings.bandGainOff232 = true;
        if (!scanConfig.bandGain)
            return false;
        scanConfig.bandGain = false;
        scanner.statusNote(qsTr("\"Own gain per band\" is off now (Scan settings): one gain for the whole scan, an even floor. Switch it on there for a lower floor in quiet bands"));
        return true;
    }
    function replaceOldFactorySettings() {
        if (defaultsSettings.version >= 208)
            return false;
        defaultsSettings.version = 208;
        var f = scanner.factorySettings(), o = f.old, n = f.now;
        function same(a, b) { return Math.abs(a - b) < 1e-6; }
        if (!(same(device_config.sampleRate, o.sampleRate)
              && same(device_config.gain, o.gain)
              && scanConfig.windowSize == o.windowSize
              && scanConfig.samplesPerSweep == o.samplesPerSweep
              && scanConfig.sweepsPerScan == o.sweepsPerScan
              && same(scanConfig.sweepOverlapRatio, o.sweepOverlapRatio)))
            return false;
        device_config.sampleRate = n.sampleRate;
        device_config.setRtlGain(n.gain);
        scanConfig.windowSize = n.windowSize;
        scanConfig.samplesPerSweep = n.samplesPerSweep;
        scanConfig.sweepsPerScan = n.sweepsPerScan;
        scanConfig.sweepOverlapRatio = n.sweepOverlapRatio;
        scanner.statusNote('Settings of the first installation replaced by the tested ones: '
                           + n.sampleRate + ' kHz, gain ' + n.gain + ' dB, window ' + n.windowSize
                           + ', ' + n.samplesPerSweep + ' x ' + n.sweepsPerScan + ' samples, overlap '
                           + n.sweepOverlapRatio + ' (Device Settings and Scan settings)');
        return true;
    }
    function syncTvPlanOnce() {
        if (bandSettings.tvSynced)
            return;
        bandSettings.tvSynced = true;
        if (themeSelect.tvPlan !== 'off')
            themeSelect.tvPlan = bandSettings.country === 'US' ? 'US' : 'EU';
    }
    Component.onCompleted: { restorePlacement(); replaceOldFactorySettings(); syncTvPlanOnce(); disableBandGainOnce(); }

    ScannerInterface {
        id: scanner
        scanConfig: scanConfig.model
        deviceInfo: device_config.device ? device_config.device: null
        gain: device_config.scanGain
        sampleRate: device_config.scanSampleRate
        passes: uiSettings.passes
        onScannerRunState: {
            scanControls.scanRunning = scanner.running;
        }
    }
}
