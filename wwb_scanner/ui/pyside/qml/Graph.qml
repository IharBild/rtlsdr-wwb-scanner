import QtQuick 2.12
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11
import WwbCompat 1.0
import QtCharts 2.13
import GraphUtils 1.0

Item {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    anchors.fill: parent

    property alias mouseDataPoint: crosshair.dataValue
    // the plot always follows the window (dark or light); the nine Qt chart themes are gone
    // (Stitch mockups, stage 6)
    property bool darkUi: true
    property color accent: "#3aa0ff"
    property string tvPlan: 'EU'
    property bool showSpurs: true
    // lines already taken out of the data: nothing to warn about, off at first
    property bool showHiddenSpurs: false
    // the selected scan in one strong colour, the others grey (View menu)
    property bool highlightSelected: true
    // a hidden selected scan: greying the others would leave no line standing out
    readonly property bool selectedHidden: !!activeSpectrum && activeSpectrum.graphVisible === false
    readonly property string levelUnit: 'dBFS/Hz'      // V21.0
    property alias levelAxis: axisY
    property alias freqAxis: axisX
    // V23.6 (UX-12): [lo, hi] MHz of the planned scan; with no scan the axes show it instead of a bare grid
    property var plannedRange: []
    onPlannedRangeChanged: showPlanned()
    function showPlanned() {
        if (chartSelect.count > 0 || plannedRange.length !== 2 || !(plannedRange[1] > plannedRange[0]))
            return;
        viewController.setDataExtents(Qt.point(plannedRange[0], -110), Qt.point(plannedRange[1], -40));
    }
    // own spurs of the RTL-SDR Blog V4 (multiples of its 28.8 MHz crystal),
    // measured without antenna: 3 dB or more above its noise (V10-V15)
    readonly property var spurFreqs: [86.4, 115.2, 144.0, 172.8, 201.6, 230.4, 259.2, 288.0,
                                      316.8, 345.6, 374.4, 403.2, 432.0, 460.8, 489.6, 518.4]
    // V20.9: what is drawn. A scan cleaned of spurs brings its own list
    // (hidden ones, and strong narrow carriers on the grid that were kept);
    // any other scan gets the known frequencies above.
    function spurMarkModel(){
        var sp = root.activeSpectrum;
        var out = [];
        var i;
        if (sp && sp.spursCleaned){
            var marks = sp.spurMarks || [];
            for (i = 0; i < marks.length; i++){
                // two switches: the lines left in the data and the hidden ones (27.12.2026)
                if (marks[i].kept ? !root.showSpurs : !root.showHiddenSpurs)
                    continue;
                out.push({'f': marks[i].f, 'db': marks[i].db, 'kept': marks[i].kept,
                          'louder': marks[i].louder === undefined ? 0 : marks[i].louder});
            }
            return out;
        }
        // a running scan that will hide its spurs: marks that vanish at its end only confuse
        // (a graph holds its scanner only while the scan runs)
        var live = sp ? sp.scanner : null;
        if (!root.showSpurs && !root.showHiddenSpurs)
            return out;
        if (!root.showHiddenSpurs && live && live.scanConfig && live.scanConfig.cleanSpurs)
            return out;
        for (i = 0; i < root.spurFreqs.length; i++){
            out.push({'f': root.spurFreqs[i], 'db': 0, 'kept': false});
        }
        return out;
    }
    // V18: what the regulator allows (strip at the bottom of the plot)
    property var regRegions: []
    property bool showRegulation: true
    property bool showLossBands: true     // V20.3: View > Lost sensitivity bands
    property bool showImageMarks: true    // V20.3: View > Removed image marks
    property bool showProductMarks: true  // V21.2: View > Dongle product marks
    property bool showIntermittentMarks: false   // V23.6 item 3: View > Intermittent signal marks (off by default)
    readonly property bool intermittentVisible: showIntermittentMarks && !!activeSpectrum &&
                                                (activeSpectrum.intermittentMarks || []).length > 0
    property bool showLegend: false       // V23.6 (UX-4): View > Legend of marks
    property alias theme: chart.theme
    property var ownFrequencies: []       // [{mhz, name}] (Bands > My frequencies)
    property bool showThreshold: false    // while Bands > Free ranges is open, and after it until it is hidden
    property real thresholdFreeMhz: -1    // free width under the threshold; below 0: not known
    signal openFreeRanges()
    signal hideThreshold()
    // the TV channel of a frequency in the plan of the graph (0: none); channels are 8 MHz (EU, 21-69) or
    // 6 MHz (US, 14-83) wide from 470 MHz
    function tvChannelAt(f) {
        if (f < 470)
            return 0;
        if (root.tvPlan === 'EU')
            return f < 862 ? 21 + Math.floor((f - 470) / 8) : 0;
        if (root.tvPlan === 'US')
            return f < 890 ? 14 + Math.floor((f - 470) / 6) : 0;
        return 0;
    }
    property real thresholdLevel: 0
    property var freeSpans: []            // [[lo, hi]] MHz: free ranges of Bands > Free ranges
    property var noRuleSpans: []          // [[lo, hi]] MHz: below the threshold, no rule of the country
    property var spectrumGraphs: []
    readonly property int scanCount: chartSelect.count      // V23.6: Changes since a scan refills its list
    // V23.6 (expert review UX-2): markers M1..M4 put with the cursor, "next peak", keys for the cursor
    property var markers: []            // [{f, y}]: MHz and dBFS/Hz
    readonly property int maxMarkers: 4
    readonly property bool cursorKeys: mouseArea.containsMouse
    function addMarkerAt(f, y) {
        var list = markers.slice();
        if (list.length >= maxMarkers)
            list.shift();                   // the oldest goes
        list.push({f: f, y: y});
        markers = list;
    }
    function addMarker() {
        if (crosshair.dataValue.x > 0)
            addMarkerAt(crosshair.dataValue.x, crosshair.dataValue.y);
    }
    function clearMarkers() { markers = [] }
    // V23.6 (UX-5): a segment of the country rules too narrow for its name carries one mark, so the colour is not
    // the only sign: a tick for licence-free, a letter for the rest, a cross for not allowed
    function statusMark(status) {
        var marks = {free: '\u2713', light: 'R', allowed: 'A', licence: 'L', limited: '!', no: '\u2717'};
        return marks[status] || '';
    }
    function markerText(i, m) { return 'M' + (i + 1) + '  ' + m.f.toFixed(3) + ' ' + qsTr("MHz") + '  ' + m.y.toFixed(1) + ' dBFS/Hz' }
    function signed(v, digits) { return (v >= 0 ? '+' : '') + v.toFixed(digits) }
    // the cursor on the point of the scan nearest to f (the highest one within reach MHz)
    function placeCursor(f, reach) {
        var series = chart.activeSeries, spectrum = root.activeSpectrum;
        if (!series || !spectrum)
            return false;
        var p = spectrum.get_peak_near(f, reach);
        if (p.x < 0)
            return false;
        var at = chart.mapToPosition(p, series);
        crosshair.setData(chart.mapToItem(crosshair, at.x, at.y), p);
        return true;
    }
    // the middle of a range of "Free ranges": scrolled into a zoomed view first
    function goToRange(lo, hi) {
        var middle = (lo + hi) / 2;
        viewController.reveal(middle, middle);
        return placeCursor(middle, 0);
    }
    function pixelMhz() { return chart.plotArea.width > 0 ? (axisX.max - axisX.min) / chart.plotArea.width : 0 }
    function cursorOrMiddle() { return crosshair.dataValue.x > 0 ? crosshair.dataValue.x : (axisX.min + axisX.max) / 2 }
    function stepCursor(direction, pixels) {
        if (!root.activeSpectrum)
            return;
        var p = root.activeSpectrum.step_from(cursorOrMiddle(), direction, pixels * pixelMhz());
        if (p.x >= 0)
            placeCursor(p.x, 0);
    }
    function jumpPeak(direction) {
        if (!root.activeSpectrum)
            return;
        var p = root.activeSpectrum.next_peak_from(cursorOrMiddle(), direction);
        if (p.x >= 0)
            placeCursor(p.x, 0);
    }
    // the levels of the other visible scans at the cursor: [{name, y}]
    function cursorOtherLevels() {
        var f = crosshair.dataValue.x, out = [], all = chartSelect.spectrumGraphs;
        if (f <= 0 || !all)
            return out;
        for (var k in all) {
            var g = all[k];
            if (!g || g === root.activeSpectrum || g.graphVisible === false)
                continue;
            var p = g.get_peak_near(f, 0);
            // audit A-5: the nearest point of a scan that does not reach f is not a reading at f
            if (p.x >= 0 && g.measured_at(f))
                out.push({name: g.name, y: p.y});
        }
        return out;
    }
    property var activeSpectrum
    property alias activeSeries: chart.activeSeries
    // redesign stage 2: verdict, remarks, first steps
    property var scanSummary: null
    property real now: Date.now() / 1000
    property string uiLanguage: 'eng'
    property string receiverName: ''
    property string country: ''
    property bool scanRunning: false
    property real scanProgress: 0
    property string scanNote: ''
    property var pendingSpans: []
    signal rulesToggled(bool on)
    signal spursToggled(bool on)
    readonly property bool liveSelected: scanRunning && !!activeSpectrum && !!activeSpectrum.scanner
    // a running scan: what it has not read yet; a finished one: what it did not measure (stage 3 of the
    // Stitch mockups). The same neutral hatch, never red: it is not a rule of the country.
    function unmeasuredOf(summary){
        var list = summary ? summary.remarks : [];
        for (var i = 0; i < list.length; i++)
            if (list[i].kind === 'not_measured')
                return list[i].spans;
        return [];
    }
    function refreshPending(){
        root.pendingSpans = root.liveSelected ? aids.pending(root.activeSpectrum.spectrum)
                                              : root.unmeasuredOf(root.scanSummary);
    }
    onScanProgressChanged: Qt.callLater(refreshPending)
    onLiveSelectedChanged: { Qt.callLater(refreshPending); Qt.callLater(updateAxisExtents) }
    signal openDevice()
    signal lookForDevice()
    signal openBands()
    signal openSettings()
    signal startScan()
    signal openSession()
    signal importScan()
    signal quickStart()
    function refreshSummary(){
        var g = root.activeSpectrum;
        if (!g || !g.spectrum || (g.scanner && g.scanner.running)){
            root.scanSummary = null;
            return;
        }
        root.scanSummary = aids.summary(g.spectrum);
    }
    onActiveSpectrumChanged: Qt.callLater(refreshSummary)
    onUiLanguageChanged: Qt.callLater(refreshSummary)
    // the points and marks of a scan arrive after it is selected
    Connections {
        target: root.activeSpectrum ? root.activeSpectrum : null
        ignoreUnknownSignals: true
        function onMinValueChanged() { Qt.callLater(root.refreshSummary) }
        function onMaxValueChanged() { Qt.callLater(root.refreshSummary) }
        function onScannerChanged() { Qt.callLater(root.refreshSummary) }
        function onSpursCleanedChanged() { Qt.callLater(root.refreshSummary) }
        function onLossBandsChanged() { Qt.callLater(root.refreshSummary) }
    }
    ScanAids { id: aids }
    RuleText { id: ruleNames }
    Theme { id: colours; dark: root.darkUi }
    // the strip is drawn at 75 % over the plot: text of the better of two
    // colours (white / near black), at least 4.5:1 in both themes
    function lum(hex) {
        var v = [1, 3, 5].map(function(i) {
            var c = parseInt(hex.substr(i, 2), 16) / 255;
            return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
        });
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2];
    }
    function textOnStrip(hex) {
        var bg = root.darkUi ? [14, 17, 22] : [255, 255, 255], m = [];
        for (var i = 0; i < 3; i++)
            m.push(Math.round(0.75 * parseInt(hex.substr(1 + 2 * i, 2), 16) + 0.25 * bg[i]));
        var h = '#' + m.map(function(c) { return (c < 16 ? '0' : '') + c.toString(16); }).join('');
        var l = lum(h);
        return (1.05 / (l + 0.05)) >= ((l + 0.05) / 0.056) ? '#ffffff' : '#0d0f11';
    }
    Timer {
        interval: 30000
        running: true
        repeat: true
        onTriggered: root.now = Date.now() / 1000
    }
    onScanSummaryChanged: { root.now = Date.now() / 1000; Qt.callLater(refreshPending) }

    signal newLiveScan(var scanner)
    signal loadFromFile(url fileName)
    signal updateAxisExtents()
    signal seriesClicked(int index)

    function setActiveSpectrum(spectrum){
        root.activeSpectrum = spectrum;
        root.activeSeries = spectrum.series;
    }

    onNewLiveScan: function(scanner) {
        var scannerArg = scanner;
        var spectrumGraph
        addModel({'scanner':scannerArg, 'isLive':true});
    }

    onSeriesClicked: function(index) {
        var spectrumGraph = root.spectrumGraphs[index];
        if (spectrumGraph)
            setActiveSpectrum(spectrumGraph);
    }

    // V20.7: delete a scan from the graph (not a running one). Its slot in
    // spectrumGraphs stays (null): the other graphs keep their index.
    function removeSpectrum(spectrum){
        if (!spectrum || (spectrum.scanner && spectrum.scanner.running))
            return false;
        var index = spectrum.index;
        if (root.spectrumGraphs[index] !== spectrum)
            return false;
        spectrum.removing = true;
        if (root.newScan === spectrum)
            root.newScan = null;
        root.spectrumGraphs[index] = null;
        chartSelect.removeItem(index);
        if (root.activeSpectrum === spectrum) {
            var next = null;
            for (var i = root.spectrumGraphs.length - 1; i >= 0; i--) {
                if (root.spectrumGraphs[i]) { next = root.spectrumGraphs[i]; break; }
            }
            root.activeSpectrum = next;
            root.activeSeries = next ? next.series : null;
        }
        // V22.14: only after the change of the selected scan. The change makes
        // the line of this scan thinner, and a line changed after it left the
        // chart was drawn once more without a chart: the program closed
        // without a message (deleting the selected scan loaded from a file)
        if (spectrum.series)
            chart.removeSeries(spectrum.series);
        spectrum.destroy();
        updateAxisExtents();
        return true;
    }

    onUpdateAxisExtents: {
        var spectrum, minValue = null, maxValue = null;
        for (var i=0;i<root.spectrumGraphs.length;i++){
            spectrum = root.spectrumGraphs[i];
            // a hidden scan is not drawn: it is not part of the range. A scan whose points are still being
            // taken in has one end set and the other not.
            if (!spectrum || spectrum.graphVisible === false
                    || (spectrum.minValue.x == 0 && spectrum.minValue.y == 0)
                    || (spectrum.maxValue.x == 0 && spectrum.maxValue.y == 0)){
                continue;
            }
            if (minValue == null){
                minValue = Qt.point(spectrum.minValue.x, spectrum.minValue.y);
            } else {
                if (spectrum.minValue.x < minValue.x){
                    minValue.x = spectrum.minValue.x;
                }
                if (spectrum.minValue.y < minValue.y){
                    minValue.y = spectrum.minValue.y;
                }
            }
            if (maxValue == null){
                maxValue = Qt.point(spectrum.maxValue.x, spectrum.maxValue.y);
            } else {
                if (spectrum.maxValue.x > maxValue.x){
                    maxValue.x = spectrum.maxValue.x;
                }
                if (spectrum.maxValue.y > maxValue.y){
                    maxValue.y = spectrum.maxValue.y;
                }
            }
        }
        if (minValue == null || maxValue == null){
            root.showPlanned();
            return;
        }
        // a running scan: the whole asked range is in view, the unread part hatched
        if (root.liveSelected && root.activeSpectrum.graphVisible !== false) {
            var asked = aids.asked(root.activeSpectrum.spectrum);
            if (asked.length === 2) {
                minValue.x = Math.min(minValue.x, asked[0]);
                maxValue.x = Math.max(maxValue.x, asked[1]);
            }
        }
        root.dataLevels = [minValue.y, maxValue.y];
        root.addHeadroom(minValue, maxValue);
        viewController.setDataExtents(minValue, maxValue);
        root.revealNewScan();
    }

    // the scan just added, until its points are there: then it is brought into view once
    property var newScan: null
    function revealNewScan(){
        var g = root.newScan;
        if (!g || !(g.maxValue.x > g.minValue.x))
            return;
        root.newScan = null;
        if (g.graphVisible === false)
            return;
        // the range that was asked for: the first tile of a running scan reaches a little past Start
        var asked = g.spectrum ? aids.asked(g.spectrum) : [];
        if (asked.length === 2)
            viewController.reveal(asked[0], asked[1]);
        else
            viewController.reveal(g.minValue.x, g.maxValue.x);
    }

    // Audit 09.12.2026: the rule strip (16 px) and the TV channel numbers (18 px)
    // are drawn inside the plot, and the level axis ended at the data: the
    // bottom of the floor and the top of the strongest peak were under them.
    // The axis now has room for both. Only the view: no level is changed.
    property var dataLevels: []
    readonly property int roomBelow: root.showRegulation && root.regRegions.length > 0 ? 30 : 10
    readonly property int roomAbove: root.tvPlan !== 'off' ? 24 : 10
    function addHeadroom(minValue, maxValue){
        var plot = chart.plotArea.height - root.roomAbove - root.roomBelow;
        if (!(plot > 40))
            return;
        var perPixel = Math.max(maxValue.y - minValue.y, 6) / plot;
        minValue.y -= root.roomBelow * perPixel;
        maxValue.y += root.roomAbove * perPixel;
    }
    onRoomBelowChanged: Qt.callLater(updateAxisExtents)
    onRoomAboveChanged: Qt.callLater(updateAxisExtents)
    Connections {
        target: chart
        function onPlotAreaChanged() {
            viewSync.restart();
            if (Math.abs(chart.plotArea.height - root.fittedHeight) > 1) {
                root.fittedHeight = chart.plotArea.height;
                Qt.callLater(root.updateAxisExtents);
            }
        }
    }
    property real fittedHeight: 0

    // The lines are drawn with about one point per pixel of the plot (QtCharts
    // strokes every line on the CPU: 15 000 points per line made a frame over
    // a second on a 4K screen at 200 %). Every scan is told how wide the plot is,
    // in logical pixels (one point per pixel of the window the user sees, not of
    // the screen: on 4K at 200 % that is half the points), and which range is shown.
    function syncView(){
        var px = Math.round(chart.plotArea.width);
        var zoomed = !viewController.isDefault;
        var lo = zoomed ? Math.min(axisX.min, axisX.max) : 0;
        var hi = zoomed ? Math.max(axisX.min, axisX.max) : 0;
        for (var i = 0; i < root.spectrumGraphs.length; i++){
            var g = root.spectrumGraphs[i];
            if (g)
                g.setView(px, lo, hi);
        }
    }
    Timer {
        id: viewSync
        interval: 120
        repeat: false
        onTriggered: root.syncView()
    }
    Connections {
        target: axisX
        function onMinChanged() { if (!viewController.isDefault) viewSync.restart() }
        function onMaxChanged() { if (!viewController.isDefault) viewSync.restart() }
    }
    Connections {
        target: viewController
        function onIsDefaultChanged() { viewSync.restart() }
    }

    // V22.15: large files are read in the background; the scan is added to
    // the graph when it has been read
    ScanFileLoader {
        id: fileLoader
        objectName: 'scanFileLoader'
        onFinished: function(token, ok) {
            if (!ok)
                return;
            addModel({}, function(obj){
                obj.load_from_loader(fileLoader, token);
            });
        }
    }

    onLoadFromFile: function(fileName) {
        if (fileLoader.start(fileName) > 0)
            return;
        var before = root.activeSpectrum;
        addModel({}, function(obj){
            if (obj.load_from_file(fileName))
                return;
            // V22.14 (uiG2-03): a file that could not be read left an empty
            // scan in the list, selected
            root.removeSpectrum(obj);
            if (before)
                root.setActiveSpectrum(before);
        });
    }

    // V23.1: the scans on the graph (no running one): what a session holds
    function sessionSpectra(){
        var out = [];
        for (var i = 0; i < root.spectrumGraphs.length; i++) {
            var g = root.spectrumGraphs[i];
            if (g && g.spectrum)
                out.push(g.spectrum);
        }
        return out;
    }

    function hasRunningScan(){
        for (var i = 0; i < root.spectrumGraphs.length; i++) {
            var g = root.spectrumGraphs[i];
            if (g && g.scanner && g.scanner.running)
                return true;
        }
        return false;
    }

    // V23.1: show the scans of the history with these numbers (an opened session)
    function openFromHistory(eids){
        for (var i = 0; i < eids.length; i++) {
            (function(eid){
                var before = root.activeSpectrum;
                addModel({}, function(obj){
                    if (obj.load_from_history(eid))
                        return;
                    root.removeSpectrum(obj);
                    if (before)
                        root.setActiveSpectrum(before);
                });
            })(eids[i]);
        }
    }

    function callable(obj){
        if (typeof(obj) == 'function'){
            return true;
        }
        return false;
    }

    function buildComponent(prnt, uri, props, callback){
        var component = Qt.createComponent(uri),
            obj;
        function onComponentReady(){
            if (component.status == Component.Ready){
                obj = component.createObject(prnt, props);
                if (callable(callback)){
                    callback(obj);
                }
            } else {
                console.error('Error creating object: ', component.errorString());
            }
        }
        if (component.status == Component.Ready){
            obj = component.createObject(prnt, props);
            if (callable(callback)){
                callback(obj);
            }
        } else if (component.status == Component.Error){
            console.error('Error creating object: ', component.errorString());
        } else {
            component.statusChanged.connect(onComponentReady);
        }
    }

    function addModel(props, callback){
        var series = chart.addMappedSeries(),
            qmlFile = 'SpectrumGraph.qml';

        if (props.isLive){
            qmlFile = 'LiveSpectrumGraph.qml';
        }
        // isLive only picks the file; the components have no such property and
        // Qt warns when it is passed to createObject
        delete props.isLive;
        props['series'] = series;
        props['graphParent'] = root;
        buildComponent(root, qmlFile, props, function(obj){
            obj.index = root.spectrumGraphs.length;
            root.spectrumGraphs.push(obj);
            root.activeSpectrum = obj;
            obj.setView(Math.round(chart.plotArea.width), 0, 0);
            root.newScan = obj;
            updateAxisExtents();
            obj.axisExtentsUpdate.connect(updateAxisExtents);
            obj.seriesClicked.connect(root.seriesClicked);
            chartSelect.addItem(obj);
            if (callable(callback)){
                callback(obj);
            }
        });
    }

    // The first-steps card is switched off for now (08.12.2026: to come back to later)
    property bool showStartGuide: false
    property bool driverMissing: false
    readonly property real sidePanelWidth: sidePanel.width
    signal installDriver()

    StartGuide {
        z: 10
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.rightMargin: sidePanel.width
        visible: root.showStartGuide && chartSelect.count === 0
        darkUi: root.darkUi
        receiver: root.receiverName
        driverMissing: root.driverMissing
        onInstallDriver: root.installDriver()
        onOpenDevice: root.openDevice()
        onLookAgain: root.lookForDevice()
        onOpenBands: root.openBands()
        onStartScan: root.startScan()
        onOpenSession: root.openSession()
        onImportScan: root.importScan()
        onQuickStart: root.quickStart()
    }

    // hot keys of the window (main.qml) move the view through these
    function zoomIn(){ viewController.zoomXBy(1 - viewController.defaultZoomIncr) }
    function zoomOut(){ viewController.zoomXBy(1 + viewController.defaultZoomIncr) }
    function scrollViewLeft(){ viewController.scrollLeft() }
    function scrollViewRight(){ viewController.scrollRight() }
    function resetView(){ viewController.reset() }

    GraphViewController {
        id: viewController
        objectName: 'graphViewController'
        axisX: axisX
        axisY: axisY
        rangeSetter: aids
    }

    GraphHViewControls {
        id: hViewControls
        objectName: 'graphViewControls'
        anchors.left: parent.left
        anchors.right: sidePanel.left
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 12            // inside the frame of the plot, as in the mockup
        visible: !viewController.isDefault   // V23.6 (UX-10): no zoom, no scroll line
        z: 6
        height: implicitHeight
        controller: viewController
        // the line and the buttons stand on the edges of the plot
        trackX: { chart.x; chart.plotArea.x; return chart.mapToItem(hViewControls, chart.plotArea.x, 0).x }
        trackWidth: chart.plotArea.width
    }

    ScanProgress {
        id: progressRow
        anchors.left: parent.left
        anchors.right: sidePanel.left
        anchors.top: parent.top
        height: implicitHeight
        running: root.scanRunning
        darkUi: root.darkUi
        progress: root.scanProgress
        // the line is as wide as the frame of the plot (12 px from both sides)
        trackX: 12
        trackWidth: Math.max(0, width - 24)
        note: root.scanNote
    }

    ScanVerdict {
        id: verdictBar
        anchors.left: parent.left
        anchors.right: sidePanel.left
        anchors.top: progressRow.bottom
        durationS: root.activeSpectrum && root.activeSpectrum.durationS ? root.activeSpectrum.durationS : 0
        height: implicitHeight
        summary: root.scanSummary
        now: root.now
        darkUi: root.darkUi
    }

    // before the first scan: whether there is a receiver, in the row of the verdict (mockup)
    Row {
        id: emptyStatus
        objectName: 'emptyStatus'
        visible: chartSelect.count === 0 && !root.scanRunning && !root.showStartGuide && verdictBar.kind === ''
        x: 16
        y: progressRow.height
        height: 32
        spacing: 8
        Rectangle {
            width: 8; height: 8; radius: 4
            anchors.verticalCenter: parent.verticalCenter
            color: root.receiverName ? colours.ok : colours.warning
        }
        Label { textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            font.bold: true
            text: root.receiverName ? qsTr("Receiver connected") : qsTr("No receiver found yet")
        }
        Label { textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            color: colours.muted
            font.pointSize: tsz.pt(9)
            text: '\u00b7  ' + qsTr("waiting for the first scan")
        }
        // the receiver can be destroyed by the supply of an active antenna or of a distribution system
        Label { textFormat: Text.PlainText
            objectName: 'dcWarning'
            anchors.verticalCenter: parent.verticalCenter
            color: colours.warning
            font.pointSize: tsz.pt(9)
            text: '\u00b7  ' + qsTr("No DC voltage on the antenna coax")
        }
    }

    // The chart keeps its place and size when the progress bar and the verdict bar appear: a change of
    // the chart size makes QtCharts rebuild and redraw every curve (a pause of up to a second at the
    // start and the end of a scan, owner 16.12.2026). The band is reserved: 32 progress + 40 verdict.
    readonly property real barsBand: Math.max(72, progressRow.height + verdictBar.height)

    ThresholdRow {
        id: thresholdBar
        // in the row of the verdict where there is room (mockup), else a row of its own
        readonly property bool inRow: root.showThreshold && verdictBar.kind !== ''
                                      && verdictBar.textEnd + contentWidth + verdictBar.rightEnd <= verdictBar.width
        x: inRow ? verdictBar.textEnd : 0
        y: inRow ? verdictBar.y : root.barsBand
        width: inRow ? contentWidth : sidePanel.x
        visible: root.showThreshold
        level: root.thresholdLevel
        freeMhz: root.thresholdFreeMhz
        darkUi: root.darkUi
        onEdit: root.openFreeRanges()
        onHide: root.hideThreshold()
    }

    RowLayout {
        anchors.left: parent.left
        anchors.right: sidePanel.left
        anchors.top: parent.top
        anchors.topMargin: Math.max(root.barsBand, root.showThreshold ? thresholdBar.y + thresholdBar.height : 0,
                                    emptyStatus.visible ? emptyStatus.y + emptyStatus.height : 0)
        anchors.bottom: parent.bottom
        spacing: 0
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.leftMargin: 12
            Layout.rightMargin: 12
            Layout.topMargin: 8
            Layout.bottomMargin: 12
            // the card of the plot (Stitch mockups): a line and 8 px corners around the plot and its axes
            Rectangle {
                objectName: 'plotFrame'
                anchors.fill: parent
                z: 5
                color: "transparent"
                radius: 8
                border.color: colours.line
                border.width: 1
            }
            ChartView {
                id: chart
                Accessible.name: qsTr("Spectrum plot")
                Accessible.role: Accessible.Graphic
                anchors.fill: parent
                antialiasing: true
                legend.visible: false
                // No series animation: the graph data is replaced as a whole
                // (fast update, V10), and an animation then replays the
                // whole line from the left edge on every update (flicker).
                animationOptions: ChartView.NoAnimation
                property var activeSeries
                theme: root.darkUi ? ChartView.ChartThemeDark : ChartView.ChartThemeLight
                margins { top: 4; bottom: 20; left: 4; right: 8 }     // the bottom: room for the scroll line inside the frame

                // Studio look: applied after the Qt chart theme (a theme
                // change resets all colours)
                function applyStudio() {
                    var d = root.darkUi;
                    chart.backgroundColor = colours.panel;
                    chart.backgroundRoundness = 0;
                    chart.dropShadowEnabled = false;
                    chart.plotAreaColor = colours.bg;
                    var axes = [axisX, axisY];
                    for (var i = 0; i < axes.length; i++) {
                        var a = axes[i];
                        a.gridLineColor = d ? "#1f262b" : "#dde3e8";
                        a.minorGridLineColor = d ? "#151b1f" : "#edf1f5";
                        a.color = d ? "#303539" : "#9aa5ad";
                        a.labelsColor = colours.muted;
                        a.labelsFont = Qt.font({family: colours.mono, pointSize: tsz.pt(9)});
                        a.titleBrush = a.labelsColor;
                    }
                }
                Component.onCompleted: Qt.callLater(applyStudio)
                Connections {
                    target: root
                    function onDarkUiChanged() { Qt.callLater(chart.applyStudio); }
                }

                // Round tick values (1/2/5 x 10^n) at any zoom, like Smaart/OSM
                function niceStep(span, n) {
                    var raw = span / n;
                    if (!(raw > 0)) return 1;
                    var p = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
                    var m = raw / p;
                    return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p;
                }
                // like niceStep, but never a smaller step than asked: labels must fit
                function wideStep(span, n) {
                    var raw = span / n;
                    if (!(raw > 0)) return 1;
                    var p = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
                    var m = raw / p;
                    return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p;
                }
                ValueAxis {
                    id: axisX
                    objectName: 'plotAxisX'
                    min: 100
                    max: 900
                    tickType: ValueAxis.TicksDynamic
                    tickAnchor: 0
                    // fewer labels in a narrow window: they were cut to "480..."
                    tickInterval: chart.wideStep(max - min, Math.max(2, Math.min(16, Math.floor(chart.plotArea.width / 48))))
                    // the unit once, as the title: on every tick it halved the number of labels
                    titleText: qsTr("MHz")
                    titleFont.pointSize: tsz.pt(9)
                    labelFormat: tickInterval >= 1 ? "%.0f" : (tickInterval >= 0.1 ? "%.1f" : "%.2f")
                }
                ValueAxis {
                    id: axisY
                    min: -160
                    max: 0
                    tickType: ValueAxis.TicksDynamic
                    tickAnchor: 0
                    tickInterval: chart.wideStep(max - min, Math.max(2, Math.min(10, Math.floor(chart.plotArea.height / 56))))
                    minorTickCount: 1
                    // V21.0 (audit A5, step 1): the unit by its name. The level is the
                    // spectral density relative to the dongle's full scale at the
                    // current gain - not dBm, although WWB calls it so.
                    // Zoomed in below 1 dB per tick the labels need a decimal
                    // (they read "-98, -98, -99, -99").
                    labelFormat: tickInterval >= 1 ? "%.0f" : "%.1f"
                    titleText: root.levelUnit
                    titleFont.pointSize: tsz.pt(9)
                }

                function addMappedSeries(){
                    var series = chart.createSeries(ChartView.SeriesTypeLine, 'foo', axisX, axisY);
                    chart.activeSeries = series;
                    return series;
                }

            }

            UHFChannels {
                id: channelLabels
                axisX: axisX
                chart: chart
                plan: root.tvPlan
                darkUi: root.darkUi
                x: chart.plotArea.x
                y: chart.plotArea.y
                width: chart.plotArea.width
                height: 18
            }

            // not read yet by the running scan: never looks free
            Item {
                id: pendingMarks
                x: chart.plotArea.x
                y: chart.plotArea.y
                width: chart.plotArea.width
                height: chart.plotArea.height
                clip: true
                Repeater {
                    objectName: 'pendingRepeater'
                    // by number: the items stay while the spans move, so the
                    // hatching is not drawn anew (and lost) at every step
                    model: root.pendingSpans.length
                    Item {
                        id: unread
                        objectName: 'unmeasuredHatch'
                        readonly property var at: root.pendingSpans[index] || [0, 0]
                        property real span: axisX.max - axisX.min
                        property real x0: span > 0 ? Math.max(0, (at[0] - axisX.min) / span * pendingMarks.width) : 0
                        property real x1: span > 0 ? Math.min(pendingMarks.width, (at[1] - axisX.min) / span * pendingMarks.width) : 0
                        visible: x1 > x0
                        x: x0
                        width: Math.max(1, x1 - x0)
                        height: pendingMarks.height
                        Item {
                            anchors.fill: parent
                            clip: true
                            // the whole plot, shown through this window of it
                            Hatch {
                                x: -unread.x
                                width: pendingMarks.width
                                height: pendingMarks.height
                                tone: root.darkUi ? '#303539' : '#c8d0d6'
                                gap: 10
                            }
                        }
                        Rectangle {
                            width: 1; height: parent.height
                            color: root.liveSelected ? root.accent : colours.traceCompareA
                        }
                    }
                }
            }

            // V18: regulation of the chosen country: a labelled strip at the
            // bottom of the plot
            Item {
                id: regStrip
                x: chart.plotArea.x
                y: chart.plotArea.y
                width: chart.plotArea.width
                height: chart.plotArea.height
                visible: root.showRegulation && root.regRegions.length > 0
                clip: true
                Repeater {
                    model: root.regRegions
                    Item {
                        objectName: 'regBandItem'
                        property real span: axisX.max - axisX.min
                        property real x0: span > 0 ? (modelData.lo - axisX.min) / span * regStrip.width : 0
                        property real x1: span > 0 ? (modelData.hi - axisX.min) / span * regStrip.width : 0
                        // 17.12.2026 (expert review GFX-1): only the part that is on the screen is made; a band
                        // from 0 MHz was 585 000 px wide while the plot started at 0..1 MHz, and its hatching
                        // was painted over all of that
                        property real cx0: Math.max(0, x0)
                        property real cx1: Math.min(regStrip.width, x1)
                        visible: x1 > 0 && x0 < regStrip.width && modelData.status != 'unknown'
                        x: cx0
                        width: Math.max(1, cx1 - cx0)
                        height: regStrip.height
                        Rectangle {
                            id: regBar
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.bottom: parent.bottom
                            height: 16
                            color: modelData.color
                            opacity: 0.75
                            border.color: root.darkUi ? '#0d0f11' : '#ffffff'
                            border.width: 1
                        }
                        Hatch {
                            anchors.fill: regBar
                            visible: modelData.status == 'no'
                            tone: '#40000000'
                            gap: 5
                        }
                        Text { textFormat: Text.PlainText
                            id: fullName
                            // in the middle of the part of the band that is on the screen (the item is that part)
                            x: (parent.width - width) / 2
                            anchors.verticalCenter: regBar.verticalCenter
                            visible: parent.width > implicitWidth + 8
                            text: ruleNames.of(modelData.status, modelData.label)
                            color: root.textOnStrip(modelData.color)
                            font.pointSize: tsz.pt(9)
                        }
                        Text { textFormat: Text.PlainText
                            objectName: 'regShort'
                            x: (parent.width - width) / 2
                            anchors.verticalCenter: regBar.verticalCenter
                            visible: parent.width >= implicitWidth + 2 && parent.width <= fullName.implicitWidth + 8
                            text: root.statusMark(modelData.status)
                            color: root.textOnStrip(modelData.color)
                            font.pointSize: tsz.pt(9)
                            font.bold: true
                        }
                    }
                }
            }

            // V20.2: bands where a strong signal next to the antenna took
            // sensitivity away (only "not above this level" is known there),
            // and removed images of strong signals
            Item {
                id: lossMarks
                x: chart.plotArea.x
                y: chart.plotArea.y
                width: chart.plotArea.width
                height: chart.plotArea.height
                clip: true
                property var bands: root.showLossBands && root.activeSpectrum && root.activeSpectrum.lossBands ? root.activeSpectrum.lossBands : []
                property var images: root.showImageMarks && root.activeSpectrum && root.activeSpectrum.imageMarks ? root.activeSpectrum.imageMarks : []
                property var products: root.showProductMarks && root.activeSpectrum && root.activeSpectrum.productMarks ? root.activeSpectrum.productMarks : []
                property var unmeasurable: root.showLossBands && root.activeSpectrum && root.activeSpectrum.unmeasurableBands ? root.activeSpectrum.unmeasurableBands : []
                // V20.4: labels below the TV channel numbers
                property real labelTop: channelLabels.visible ? channelLabels.height + 4 : 4
                Repeater {
                    objectName: 'lossBandRepeater'
                    model: lossMarks.bands
                    Item {
                        objectName: 'lossBandItem'
                        property real span: axisX.max - axisX.min
                        property real x0: span > 0 ? (modelData.lo - axisX.min) / span * lossMarks.width : 0
                        property real x1: span > 0 ? (modelData.hi - axisX.min) / span * lossMarks.width : 0
                        visible: x1 > 0 && x0 < lossMarks.width
                        x: Math.max(0, x0)                  // GFX-1: only the part on the screen
                        width: Math.max(2, Math.min(lossMarks.width, x1) - Math.max(0, x0))
                        height: lossMarks.height
                        Rectangle {
                            anchors.fill: parent
                            color: root.darkUi ? '#f59e0b' : '#8a5a00'
                            opacity: 0.07
                        }
                        Hatch { anchors.fill: parent; tone: '#40e0a030'; gap: 12 }
                        Rectangle {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            height: 2
                            color: root.darkUi ? '#f59e0b' : '#8a5a00'
                            opacity: 0.8
                        }
                        Text { textFormat: Text.PlainText
                            anchors.top: parent.top
                            anchors.topMargin: lossMarks.labelTop
                            anchors.horizontalCenter: parent.horizontalCenter
                            visible: parent.width > implicitWidth + 4
                            text: qsTr("-%1 dB sens.").arg(modelData.db.toFixed(0))
                            color: root.darkUi ? '#f59e0b' : '#8a5a00'
                            font.pointSize: tsz.pt(9)
                            style: Text.Outline
                            styleColor: root.darkUi ? '#cc0e1116' : '#ccffffff'
                        }
                    }
                }
                // V20.4: the dongle clipped here even at the lowest gain
                Repeater {
                    objectName: 'unmeasurableRepeater'
                    model: lossMarks.unmeasurable
                    Item {
                        objectName: 'unmeasurableItem'
                        property real span: axisX.max - axisX.min
                        property real x0: span > 0 ? (modelData.lo - axisX.min) / span * lossMarks.width : 0
                        property real x1: span > 0 ? (modelData.hi - axisX.min) / span * lossMarks.width : 0
                        visible: x1 > 0 && x0 < lossMarks.width
                        x: Math.max(0, x0)                  // GFX-1: only the part on the screen
                        width: Math.max(2, Math.min(lossMarks.width, x1) - Math.max(0, x0))
                        height: lossMarks.height
                        Rectangle {
                            anchors.fill: parent
                            color: '#d84040'
                            opacity: 0.07
                        }
                        Hatch { anchors.fill: parent; tone: '#60d84040'; gap: 8 }
                        Rectangle {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.topMargin: 2
                            height: 2
                            color: '#d84040'
                            opacity: 0.9
                        }
                        Text { textFormat: Text.PlainText
                            anchors.top: parent.top
                            anchors.topMargin: lossMarks.labelTop + 12
                            anchors.horizontalCenter: parent.horizontalCenter
                            visible: parent.width > implicitWidth + 4
                            text: qsTr("not measurable")
                            color: root.darkUi ? '#e06060' : '#b02525'
                            font.pointSize: tsz.pt(9)
                            style: Text.Outline
                            styleColor: root.darkUi ? '#cc0e1116' : '#ccffffff'
                        }
                    }
                }
                Repeater {
                    objectName: 'imageMarkRepeater'
                    model: lossMarks.images
                    Item {
                        property real span: axisX.max - axisX.min
                        visible: span > 0 && modelData.f >= axisX.min && modelData.f <= axisX.max
                        x: span > 0 ? (modelData.f - axisX.min) / span * lossMarks.width : 0
                        width: 1
                        height: lossMarks.height
                        Rectangle {
                            width: 1
                            height: parent.height
                            color: root.darkUi ? '#9a7cd8' : '#6b4bb8'
                            opacity: 0.45
                        }
                        Text { textFormat: Text.PlainText
                            visible: parent.span < 100
                            // V20.9: an image is left in the scan unless hiding is switched on
                            text: (modelData.hidden ? qsTr("image of %1 (hidden)") : qsTr("image? of %1")).arg(modelData.of.toFixed(3))
                            color: root.darkUi ? '#9a7cd8' : '#6b4bb8'
                            opacity: 0.9
                            font.pointSize: tsz.pt(9)
                            style: Text.Outline
                            styleColor: root.darkUi ? '#cc0e1116' : '#ccffffff'
                            rotation: -90
                            transformOrigin: Item.TopLeft
                            x: 2
                            y: parent.height - 4
                        }
                    }
                }
                // V21.2: a peak that fell with the gain like a product of the
                // dongle (second-gain check); it stays in the scan
                Repeater {
                    objectName: 'productMarkRepeater'
                    model: lossMarks.products
                    Item {
                        property real span: axisX.max - axisX.min
                        visible: span > 0 && modelData.f >= axisX.min && modelData.f <= axisX.max
                        x: span > 0 ? (modelData.f - axisX.min) / span * lossMarks.width : 0
                        width: 1
                        height: lossMarks.height
                        Rectangle {
                            width: 1
                            height: parent.height
                            color: root.darkUi ? '#e0569a' : '#b02a74'
                            opacity: 0.5
                        }
                        Text { textFormat: Text.PlainText
                            visible: parent.span < 100
                            text: qsTr("dongle product (-%1 dB at -%2 dB gain)").arg(modelData.delta.toFixed(0)).arg(modelData.drop.toFixed(0))
                            color: root.darkUi ? '#e0569a' : '#b02a74'
                            opacity: 0.95
                            font.pointSize: tsz.pt(9)
                            style: Text.Outline
                            styleColor: root.darkUi ? '#cc0e1116' : '#ccffffff'
                            rotation: -90
                            transformOrigin: Item.TopLeft
                            x: 2
                            y: parent.height - 4
                        }
                    }
                }
            }

            // own frequencies and the threshold of the free ranges: only drawn
            Item {
                id: ownMarks
                x: chart.plotArea.x
                y: chart.plotArea.y
                width: chart.plotArea.width
                height: chart.plotArea.height
                clip: true
                Repeater {
                    model: root.ownFrequencies
                    Item {
                        objectName: 'ownMark'
                        property real span: axisX.max - axisX.min
                        visible: span > 0 && modelData.mhz >= axisX.min && modelData.mhz <= axisX.max
                        x: span > 0 ? (modelData.mhz - axisX.min) / span * ownMarks.width : 0
                        height: ownMarks.height
                        // W-10: many of them side by side would cover the curve (and green also means "free"):
                        // closer than 14 px to another one they are short ticks at the top edge
                        property real nearest: {
                            var best = Infinity, list = root.ownFrequencies;
                            for (var i = 0; i < list.length; i++)
                                if (i !== index)
                                    best = Math.min(best, Math.abs(list[i].mhz - modelData.mhz));
                            return best;
                        }
                        property bool crowded: span > 0 && nearest / span * ownMarks.width < 14
                        Rectangle {
                            objectName: 'ownLine'
                            width: 2; x: -1; height: parent.crowded ? 12 : parent.height
                            color: '#43b05c'; opacity: 0.8
                        }
                        Text { textFormat: Text.PlainText
                            objectName: 'ownName'
                            visible: !parent.crowded
                            text: modelData.name ? modelData.name : modelData.mhz.toFixed(3)
                            color: root.darkUi ? '#43b05c' : '#1d7a35'
                            font.pointSize: tsz.pt(9)
                            style: Text.Outline
                            styleColor: root.darkUi ? '#cc0e1116' : '#ccffffff'
                            rotation: -90
                            transformOrigin: Item.TopLeft
                            x: 3
                            y: 24 + implicitWidth       // under the TV channel numbers
                        }
                    }
                }
                // below the threshold, but no rule of the country: grey, so that green stays "free and allowed"
                Repeater {
                    objectName: 'noRuleSpanRepeater'
                    model: root.showThreshold ? root.noRuleSpans : []
                    Rectangle {
                        objectName: 'noRuleBand'
                        property real span: axisX.max - axisX.min
                        visible: span > 0 && modelData[1] > axisX.min && modelData[0] < axisX.max
                        x: span > 0 ? Math.max(0, (modelData[0] - axisX.min) / span * ownMarks.width) : 0
                        width: span > 0 ? Math.max(2, Math.min(ownMarks.width, (modelData[1] - axisX.min) / span * ownMarks.width) - x) : 0
                        height: ownMarks.height
                        color: '#8a93a0'
                        opacity: 0.14
                    }
                }
                // UX research R5: the free ranges as green bands, as WSM shows them
                Repeater {
                    objectName: 'freeSpanRepeater'
                    model: root.showThreshold ? root.freeSpans : []
                    Item {
                        property real span: axisX.max - axisX.min
                        visible: span > 0 && modelData[1] > axisX.min && modelData[0] < axisX.max
                        x: span > 0 ? Math.max(0, (modelData[0] - axisX.min) / span * ownMarks.width) : 0
                        width: span > 0 ? Math.max(2, Math.min(ownMarks.width, (modelData[1] - axisX.min) / span * ownMarks.width) - x) : 0
                        height: ownMarks.height
                        Rectangle {
                            objectName: 'freeBand'
                            anchors.fill: parent
                            color: root.darkUi ? '#5fd07a' : '#1d8a3a'
                            opacity: 0.24                // UX-3: 0.12 was 1.2:1 on the plot
                        }
                        // UX-3: a solid track along the foot of the plot, readable where the band is not
                        Rectangle {
                            objectName: 'freeTrack'
                            width: parent.width
                            height: 6
                            // above the strip of the country rules (16 px), when it is there
                            y: parent.height - height - (root.showRegulation && root.regRegions.length > 0 ? 17 : 0)
                            color: root.darkUi ? '#5fd07a' : '#1d8a3a'
                            opacity: 0.9
                        }
                    }
                }
                Rectangle {
                    id: thresholdLine
                    objectName: 'thresholdLine'
                    property real span: axisY.max - axisY.min
                    visible: root.showThreshold && span > 0
                             && root.thresholdLevel >= axisY.min && root.thresholdLevel <= axisY.max
                    y: span > 0 ? (axisY.max - root.thresholdLevel) / span * ownMarks.height : 0
                    width: ownMarks.width
                    height: 1
                    color: colours.threshold
                }
                Rectangle {
                    objectName: 'thresholdTag'
                    readonly property alias text: tagLabel.text
                    visible: thresholdLine.visible
                    x: 2
                    y: thresholdLine.y - height / 2
                    width: tagLabel.implicitWidth + 8
                    height: tagLabel.implicitHeight + 2
                    radius: 3
                    color: colours.card
                    border.color: colours.threshold
                    Label { textFormat: Text.PlainText
                        id: tagLabel
                        anchors.centerIn: parent
                        text: root.thresholdLevel.toFixed(0)
                        color: colours.threshold
                        font.family: colours.mono
                        font.pointSize: tsz.pt(9)
                    }
                }
            }

            // V23.6 item 3: where one tile read a signal 3 dB or more louder than the average of the tiles (drawn only)
            Item {
                id: intermittentMarks
                x: chart.plotArea.x
                y: chart.plotArea.y
                width: chart.plotArea.width
                height: chart.plotArea.height
                visible: root.intermittentVisible
                clip: true
                Repeater {
                    objectName: 'intermittentMarkRepeater'
                    model: root.intermittentVisible ? root.activeSpectrum.intermittentMarks : []
                    Rectangle {
                        property real span: axisX.max - axisX.min
                        visible: span > 0 && modelData.f >= axisX.min && modelData.f <= axisX.max
                        x: span > 0 ? (modelData.f - axisX.min) / span * intermittentMarks.width - 1 : 0
                        y: 0
                        width: 2
                        height: 12
                        color: '#2dd4bf'
                    }
                }
            }

            // V16: marks of the dongle's own spurs (not in the data, only drawn)
            Item {
                id: spurMarks
                x: chart.plotArea.x
                y: chart.plotArea.y
                width: chart.plotArea.width
                height: chart.plotArea.height
                visible: root.showSpurs || root.showHiddenSpurs
                clip: true
                // 27.12.2026: 70 lines of the full height hid the curve. A wide view has a tick at the bottom;
                // the full line and its text come from this width of the view down
                readonly property real fullLineSpan: 100
                Repeater {
                    objectName: 'spurMarkRepeater'
                    model: root.spurMarkModel()
                    Item {
                        property real f: modelData.f
                        property bool kept: modelData.kept
                        property real span: axisX.max - axisX.min
                        visible: span > 0 && f >= axisX.min && f <= axisX.max
                        x: span > 0 ? (f - axisX.min) / span * spurMarks.width : 0
                        width: 1
                        height: spurMarks.height
                        Rectangle {
                            objectName: 'spurLine'
                            readonly property bool full: parent.kept && parent.span <= spurMarks.fullLineSpan
                            width: parent.kept && !full ? 2 : 1
                            y: full ? 0 : parent.height - (parent.kept ? 32 : 26)
                            height: full ? parent.height : parent.kept ? 16 : 10
                            color: parent.kept ? '#ff9d2e' : '#c8913a'
                            opacity: parent.kept ? 0.8 : 0.9
                        }
                        Text { textFormat: Text.PlainText
                            visible: parent.kept && parent.span <= spurMarks.fullLineSpan
                            // V20.9: a strong narrow carrier on the spur grid is not hidden
                            text: parent.kept
                                  ? (modelData.louder >= 3
                                     ? qsTr("own frequency, %1 dB louder than without antenna: pickup?").arg(modelData.louder.toFixed(0))
                                     : qsTr("on spur grid +%1 dB: kept").arg(modelData.db.toFixed(0)))
                                  : qsTr("spur %1").arg(parent.f.toFixed(1))
                            color: root.darkUi ? (parent.kept ? '#ff9d2e' : '#c8913a') : (parent.kept ? '#a85a00' : '#8a5e10')
                            opacity: parent.kept ? 1.0 : 0.8
                            font.pointSize: tsz.pt(9)
                            style: Text.Outline
                            styleColor: root.darkUi ? '#cc0e1116' : '#ccffffff'
                            rotation: -90
                            transformOrigin: Item.TopLeft
                            x: 2
                            y: parent.height - (parent.kept ? 4 : 28)
                        }
                    }
                }
            }

            // V23.6 (UX-4): what the colours of the marks mean; only the marks that are switched on
            Rectangle {
                id: marksLegend
                objectName: 'marksLegend'
                visible: root.showLegend && legendModel.length > 0
                readonly property var legendModel: {
                    var rows = [];
                    if (root.showLossBands)
                        rows.push({key: 'loss', color: root.darkUi ? '#f59e0b' : '#8a5a00', text: qsTr("Lost sensitivity near a strong signal")});
                    rows.push({key: 'unmeasurable', color: '#d84040', text: qsTr("Not measurable: the dongle clipped")});
                    if (root.showImageMarks)
                        rows.push({key: 'image', color: root.darkUi ? '#9a7cd8' : '#6b4bb8', text: qsTr("Possible image of a strong signal")});
                    if (root.showProductMarks)
                        rows.push({key: 'product', color: root.darkUi ? '#e0569a' : '#b02a74', text: qsTr("Product of the dongle")});
                    if (root.showSpurs || root.showHiddenSpurs)
                        rows.push({key: 'spur', color: root.darkUi ? '#c8913a' : '#8a5e10', text: qsTr("Spur of the dongle, hidden")});
                    if (root.showSpurs)
                        rows.push({key: 'spurKept', color: root.darkUi ? '#ff9d2e' : '#a85a00', text: qsTr("Strong carrier on the spur grid, kept")});
                    if (root.showThreshold) {
                        rows.push({key: 'free', color: root.darkUi ? '#5fd07a' : '#1d8a3a', text: qsTr("Free range")});
                        rows.push({key: 'threshold', color: colours.threshold, text: qsTr("Threshold of the free ranges")});
                    }
                    if (root.ownFrequencies.length > 0)
                        rows.push({key: 'own', color: '#43b05c', text: qsTr("My frequency")});
                    return rows;
                }
                x: chart.plotArea.x + chart.plotArea.width - width - 8      // right: the threshold tag is at the left
                y: chart.plotArea.y + chart.plotArea.height - height - 28
                width: legendColumn.implicitWidth + 16
                height: legendColumn.implicitHeight + 12
                radius: 4
                color: colours.card
                opacity: 0.94
                border.color: colours.line
                Column {
                    id: legendColumn
                    x: 8
                    y: 6
                    spacing: 3
                    Repeater {
                        model: marksLegend.legendModel
                        Row {
                            objectName: 'legendRow'
                            property string key: modelData.key
                            spacing: 8
                            Rectangle { width: 14; height: 8; radius: 1; color: modelData.color; anchors.verticalCenter: parent.verticalCenter }
                            Label { textFormat: Text.PlainText; text: modelData.text; color: colours.muted; font.pointSize: tsz.pt(9) }
                        }
                    }
                }
            }

            // the empty plot of the mockup: a grid without numbers (nothing is measured yet) and a card
            Item {
                id: emptyState
                objectName: 'emptyGrid'
                anchors.fill: parent
                anchors.margins: 12
                visible: emptyStatus.visible
                z: 5
                Repeater {
                    model: 9
                    Rectangle {
                        x: Math.round(index * (emptyState.width - 1) / 8)
                        width: 1; height: emptyState.height
                        color: colours.line; opacity: 0.6
                    }
                }
                Repeater {
                    model: 7
                    Rectangle {
                        y: Math.round(index * (emptyState.height - 1) / 6)
                        height: 1; width: emptyState.width
                        color: colours.line; opacity: 0.6
                    }
                }
                Rectangle {
                    objectName: 'emptyCard'
                    anchors.centerIn: parent
                    width: Math.min(448, emptyState.width - 16)
                    height: Math.min(emptyBody.implicitHeight + 48, emptyState.height)
                    radius: 10
                    color: colours.card
                    border.color: colours.line
                    clip: true
                    ColumnLayout {
                        id: emptyBody
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 24 }
                        spacing: 10
                        Rectangle {
                            Layout.alignment: Qt.AlignHCenter
                            implicitWidth: 48; implicitHeight: 48; radius: 24
                            color: Qt.rgba(colours.accent.r, colours.accent.g, colours.accent.b, 0.18)
                            border.color: colours.accent
                            Row {
                                anchors.centerIn: parent
                                spacing: 3
                                Repeater {
                                    model: [8, 16, 22, 12, 6]
                                    Rectangle {
                                        width: 2; height: modelData; radius: 1
                                        anchors.verticalCenter: parent.verticalCenter
                                        color: colours.accent
                                    }
                                }
                            }
                        }
                        Label { textFormat: Text.PlainText
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            wrapMode: Text.Wrap
                            font.bold: true
                            font.pixelSize: tsz.pt(18)
                            text: qsTr("No scan yet")
                        }
                        Label { textFormat: Text.PlainText
                            objectName: 'emptyHint'
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            wrapMode: Text.Wrap
                            color: colours.muted
                            text: root.receiverName
                                  ? qsTr("Start the first scan, or choose the bands of the systems you bring.")
                                  : qsTr("Plug the receiver in. Then start the first scan, or choose the bands of the systems you bring.")
                        }
                        // a Flow kept the width of the first language: after a change of the language the
                        // second button fell under the first, at its left edge
                        GridLayout {
                            objectName: 'emptyButtons'
                            Layout.alignment: Qt.AlignHCenter
                            Layout.topMargin: 6
                            columnSpacing: 8; rowSpacing: 8
                            columns: emptyStart.implicitWidth + emptyBands.implicitWidth + columnSpacing <= emptyBody.width ? 2 : 1
                            Button {
                                id: emptyStart
                                objectName: 'emptyStart'
                                Layout.alignment: Qt.AlignHCenter
                                text: '\u25b7  ' + qsTr("Start the first scan")
                                implicitHeight: 34
                                leftPadding: 14; rightPadding: 14
                                palette.buttonText: '#ffffff'
                                background: PrimaryBackground { control: emptyStart }
                                onClicked: root.startScan()
                            }
                            Button {
                                id: emptyBands
                                objectName: 'emptyBands'
                                Layout.alignment: Qt.AlignHCenter
                                text: qsTr("Choose bands...")
                                implicitHeight: 34
                                leftPadding: 14; rightPadding: 14
                                onClicked: root.openBands()
                            }
                        }
                    }
                }
            }

            Crosshair {
                id: crosshair
                objectName: 'crosshairArea'
                x: chart.plotArea.x
                y: chart.plotArea.y
                width: chart.plotArea.width
                height: chart.plotArea.height
                enabled: false
                // 4.5:1 and more on the plot in both themes; the old blue was 2.2:1 on the dark one
                fgColor: Qt.rgba(colours.accent.r, colours.accent.g, colours.accent.b, 0.85)
            }

            // the markers M1..M4: a line over the plot and a flag at its top
            Repeater {
                model: root.markers
                delegate: Item {
                    objectName: 'markerItem'
                    readonly property real span: axisX.max - axisX.min
                    x: chart.plotArea.x + (span > 0 ? (modelData.f - axisX.min) / span * chart.plotArea.width : 0)
                    y: chart.plotArea.y
                    width: 1
                    height: chart.plotArea.height
                    z: 4
                    visible: span > 0 && modelData.f >= axisX.min && modelData.f <= axisX.max
                    Rectangle { objectName: 'markerLine'; anchors.fill: parent; color: colours.marker; opacity: 0.9 }
                    Rectangle {
                        x: 3; y: 2 + index * 18
                        width: flag.implicitWidth + 8; height: flag.implicitHeight + 2
                        radius: 3
                        color: colours.raised
                        border.color: colours.marker
                        Label { textFormat: Text.PlainText
                            id: flag
                            anchors.centerIn: parent
                            text: 'M' + (index + 1)
                            font.family: colours.mono; font.pointSize: tsz.pt(9); font.bold: true
                            color: colours.marker
                        }
                    }
                }
            }
            Rectangle {
                id: markerBox
                objectName: 'markerBox'
                visible: root.markers.length > 0
                z: 5
                x: chart.plotArea.x + 8
                y: chart.plotArea.y + 8
                width: markerColumn.implicitWidth + 14
                height: markerColumn.implicitHeight + 8
                radius: 8
                color: colours.raised
                border.color: colours.line
                Column {
                    id: markerColumn
                    anchors.centerIn: parent
                    Repeater {
                        model: root.markers
                        Label { textFormat: Text.PlainText
                            objectName: 'markerRow'
                            text: root.markerText(index, modelData)
                            font.family: colours.mono; font.pointSize: tsz.pt(9)
                            color: colours.marker
                        }
                    }
                    Label { textFormat: Text.PlainText
                        objectName: 'markerDelta'
                        readonly property int n: root.markers.length
                        visible: n >= 2
                        text: n < 2 ? '' : '\u0394 M' + (n - 1) + '\u2192M' + n + '  '
                              + root.signed(root.markers[n - 1].f - root.markers[n - 2].f, 3) + ' ' + qsTr("MHz") + '  '
                              + root.signed(root.markers[n - 1].y - root.markers[n - 2].y, 1) + ' dB'
                        font.family: colours.mono; font.pointSize: tsz.pt(9); font.bold: true
                    }
                }
            }

            Rectangle {
                id: cursorPlaque
                objectName: 'cursorPlaque'
                readonly property var rule: {
                    var rr = root.regRegions, f = crosshair.dataValue.x;
                    if (root.showRegulation && rr && f > 0)
                        for (var i = 0; i < rr.length; i++)
                            if (f >= rr[i].lo && f < rr[i].hi) return rr[i];
                    return null;
                }
                z: 5
                visible: mouseArea.containsMouse && crosshair.dataValue.x > 0 && crosshair.dataPos.x > 0
                width: plaque.implicitWidth + 14
                height: plaque.implicitHeight + 8
                x: crosshair.x + crosshair.dataPos.x + 10 + width > crosshair.x + crosshair.width
                   ? crosshair.x + crosshair.dataPos.x - width - 10 : crosshair.x + crosshair.dataPos.x + 10
                y: Math.max(crosshair.y, Math.min(crosshair.y + crosshair.height - height,
                                                  crosshair.y + crosshair.dataPos.y - height - 8))
                radius: 8
                color: colours.raised
                border.color: colours.line
                Column {
                    id: plaque
                    anchors.centerIn: parent
                    Label { textFormat: Text.PlainText; text: crosshair.dataValue.x.toFixed(3) + ' ' + qsTr("MHz"); font.family: colours.mono; font.pointSize: tsz.pt(9) }
                    Label { textFormat: Text.PlainText
                        readonly property int channel: root.tvChannelAt(crosshair.dataValue.x)
                        visible: channel > 0
                        text: qsTr("TV %1").arg(channel)
                        font.family: colours.mono
                        font.pointSize: tsz.pt(9)
                        color: colours.muted
                    }
                    Label { textFormat: Text.PlainText; text: crosshair.dataValue.y.toFixed(1) + ' dBFS/Hz'; font.family: colours.mono; font.pointSize: tsz.pt(9); color: root.accent }
                    Label { textFormat: Text.PlainText
                        objectName: 'floorLine'
                        // the level over the median of the scan chosen
                        readonly property real floorDb: root.activeSpectrum && crosshair.dataValue.x > 0
                                                        ? root.activeSpectrum.floor_level() : -1000
                        visible: floorDb > -999
                        text: root.signed(crosshair.dataValue.y - floorDb, 1) + ' ' + qsTr("dB") + ' ' + qsTr("over the floor")
                        font.family: colours.mono
                        font.pointSize: tsz.pt(9)
                        color: colours.muted
                    }
                    Repeater {
                        model: crosshair.dataValue.x > 0 ? root.cursorOtherLevels() : []
                        Label { textFormat: Text.PlainText
                            objectName: 'otherLevel'
                            text: modelData.name + '  ' + modelData.y.toFixed(1) + ' dBFS/Hz'
                            font.family: colours.mono
                            font.pointSize: tsz.pt(9)
                            color: colours.muted
                        }
                    }
                    Label { textFormat: Text.PlainText
                        objectName: 'tilePeakLine'
                        // V23.6: one tile read the point this much louder than the average of the tiles
                        readonly property point tp: root.activeSpectrum && cursorPlaque.visible
                                                    ? root.activeSpectrum.tile_peak_gain(crosshair.dataValue.x) : Qt.point(0, -1)
                        visible: tp.y >= 3
                        text: qsTr("peak in one tile") + ' ' + tp.x.toFixed(1) + ' dBFS/Hz (+' + tp.y.toFixed(1) + ' dB)'
                        font.family: colours.mono
                        font.pointSize: tsz.pt(9)
                        color: colours.muted
                    }
                    Row {
                        readonly property var r: parent.parent.rule
                        visible: !!r
                        spacing: 4
                        Rectangle {
                            width: 8; height: 8; radius: 2
                            anchors.verticalCenter: parent.verticalCenter
                            color: parent.r ? parent.r.color : 'transparent'
                        }
                        Label { textFormat: Text.PlainText
                            text: parent.r ? root.country + ': ' + ruleNames.of(parent.r.status, parent.r.label) : ''
                            font.pointSize: tsz.pt(9)
                        }
                    }
                    Label { textFormat: Text.PlainText
                        // a mark of a spur within 4 px of the cursor (a kept one has no text in a wide view)
                        readonly property var spur: {
                            var f = crosshair.dataValue.x, all = root.spurMarkModel();
                            var near = chart.plotArea.width > 0 ? 4 * (axisX.max - axisX.min) / chart.plotArea.width : 0;
                            for (var i = 0; i < all.length; i++)
                                if (Math.abs(all[i].f - f) <= near) return all[i];
                            return null;
                        }
                        visible: !!spur
                        text: !spur ? '' : spur.kept ? qsTr("on the frequency of the dongle's own noise, kept") : qsTr("spur %1").arg(spur.f.toFixed(1))
                        color: colours.muted
                        font.pointSize: tsz.pt(9)
                    }
                }
            }

            // drag to move a zoomed graph; a click still selects a line
            DragHandler {
                target: null
                property real last: 0
                onActiveChanged: last = 0
                onTranslationChanged: {
                    if (!active || !(chart.plotArea.width > 0))
                        return;
                    var dx = translation.x - last;
                    last = translation.x;
                    viewController.panBy(-dx / chart.plotArea.width * (axisX.max - axisX.min));
                }
            }

            MouseArea {
                id: mouseArea
                objectName: 'chartMouse'
                anchors.fill: parent
                hoverEnabled: true
                propagateComposedEvents: true
                // the lines and the plaque go away with the mouse
                onContainsMouseChanged: if (!containsMouse) crosshair.setData(Qt.point(-1, -1), Qt.point(-1, -1))

                property point dataPoint: Qt.point(0, 0)
                property point dataPos: Qt.point(0, 0)

                // Alt: the nearest point instead of the highest one within 3 px
                property bool rawPoint: false
                onPositionChanged: function(mouse) {
                    mouse.accepted = false;
                    mouseArea.rawPoint = (mouse.modifiers & Qt.AltModifier) !== 0;
                    if (!mouseArea.containsMouse){
                        return;
                    }
                    var pt = mouseArea.mapToGlobal(mouse.x, mouse.y);
                    timedMouse.setPoint(pt);
                }

                onWheel: function(wheel) {
                    var at = mapToItem(chart, wheel.x, wheel.y), plot = chart.plotArea;
                    var notches = wheel.angleDelta.y / 120;
                    if (!notches || at.x < plot.x || at.x > plot.x + plot.width
                            || at.y < plot.y || at.y > plot.y + plot.height) {
                        wheel.accepted = false;
                        return;
                    }
                    var f = axisX.min + (at.x - plot.x) / plot.width * (axisX.max - axisX.min);
                    viewController.zoomXAt(Math.pow(1 + viewController.defaultZoomIncr, -notches), f);
                }
                onClicked: function(mouse) { mouse.accepted = false }
                onPressed: function(mouse) { mouse.accepted = false }
                onReleased: function(mouse) { mouse.accepted = false }

                // a zoom or a scroll without the mouse (keys, buttons): the cursor under the mouse reads the
                // new view; one placed with the keys keeps its frequency and moves (audit 22.12.2026, B-7)
                function followView() {
                    if (crosshair.dataValue.x <= 0)
                        return;
                    if (mouseArea.containsMouse && timedMouse.point) {
                        timedMouse.setPoint(timedMouse.point);
                        return;
                    }
                    var value = Qt.point(crosshair.dataValue.x, crosshair.dataValue.y);
                    if (value.x < axisX.min || value.x > axisX.max) {
                        crosshair.setData(Qt.point(-1, -1), Qt.point(-1, -1));
                        return;
                    }
                    var at = chart.mapToPosition(value, series);
                    crosshair.setData(chart.mapToItem(crosshair, at.x, at.y), value);
                }
                Connections {
                    target: axisX
                    function onMinChanged() { Qt.callLater(mouseArea.followView) }
                    function onMaxChanged() { Qt.callLater(mouseArea.followView) }
                }

                // 17.12.2026 (expert review UX-2a): another scan was chosen (or none): the plate is made again
                // from it; it kept the level of the scan chosen before until the mouse moved
                Connections {
                    target: root
                    function onActiveSpectrumChanged() {
                        if (crosshair.dataValue.x <= 0 || !timedMouse.point) return;
                        if (root.activeSpectrum) timedMouse.setPoint(timedMouse.point);
                        else {
                            timedMouse.stop();
                            crosshair.setData(Qt.point(-1, -1), Qt.point(-1, -1));
                        }
                    }
                }

                Timer {
                    id: timedMouse
                    interval: 1
                    repeat: false
                    property var point

                    function setPoint(pt) {
                        timedMouse.stop();
                        timedMouse.point = pt;
                        timedMouse.start();
                    }

                    onTriggered: {
                        var series = chart.activeSeries,
                            spectrum = root.activeSpectrum;
                        if (!series || !spectrum){
                            return;
                        }
                        var pos = chart.mapFromGlobal(timedMouse.point.x, timedMouse.point.y),
                            mouseDataPoint = chart.mapToValue(pos, series),
                            reach = chart.plotArea.width > 0 && !mouseArea.rawPoint
                                    ? 3 * (axisX.max - axisX.min) / chart.plotArea.width : 0,
                            dataPoint = spectrum.get_peak_near(mouseDataPoint.x, reach),
                            dataPos;
                        if (dataPoint.x < 0) {
                            dataPos = dataPoint;
                        } else {
                            dataPos = chart.mapToPosition(dataPoint, series);
                            dataPos = chart.mapToItem(crosshair, dataPos.x, dataPos.y);
                        }
                        crosshair.setData(dataPos, dataPoint);
                    }
                }
            }
        }

    }
    // the inspector of the mockups: 304 px wide, on the "low" surface, a line on its left edge
    Rectangle {
      id: sidePanel
      objectName: 'sidePanel'
      // a narrow window gives the width to the frequencies
      readonly property int listWidth: root.width < 1200 ? 256 : 304
      width: listWidth
      anchors { top: parent.top; bottom: parent.bottom; right: parent.right }
      color: colours.card
      Rectangle { anchors { left: parent.left; top: parent.top; bottom: parent.bottom } width: 1; color: colours.line }
    ColumnLayout {
      id: side
      anchors.fill: parent
      anchors.margins: 12
      anchors.leftMargin: 13
      spacing: 12
      // what the colours of the curves mean, on top of the list (mockup); for two scans or more
      Item {
        objectName: 'scanLegend'
        readonly property bool wanted: (root.highlightSelected && chartSelect.count > 1) || root.intermittentVisible
        visible: wanted
        Layout.fillWidth: true
        Layout.preferredHeight: legendFlow.implicitHeight + 8
        Flow {
          id: legendFlow
          anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 4 }
          spacing: 14
          Repeater {
            model: {
              var m = [];
              if (root.highlightSelected && chartSelect.count > 1) {
                m.push({c: colours.traceActive, t: qsTr("selected scan")});
              }
              if (root.intermittentVisible)
                m.push({c: '#2dd4bf', t: qsTr("peak 3 dB or more over the average (intermittent)"), tick: true});
              return m;
            }
            Row {
              objectName: modelData.tick ? 'intermittentLegend' : ''
              spacing: 6
              Rectangle { width: modelData.tick ? 2 : 14; height: modelData.tick ? 12 : 3; color: modelData.c; anchors.verticalCenter: parent.verticalCenter }
              Label { textFormat: Text.PlainText
                text: modelData.t
                font.pointSize: tsz.pt(9)
                color: colours.muted
                // a long text goes on the next line, not over the edge of the window
                width: Math.min(implicitWidth, legendFlow.width - 20)
                wrapMode: Text.Wrap
              }
            }
          }
        }
        Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: colours.line }
      }
      ChartSelect {
        id: chartSelect
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 90
        activeSpectrum: root.activeSpectrum
        now: root.now
        aids: aids
        scanRunning: root.scanRunning
        scanProgress: root.scanProgress

        onSelected: function(spectrum, state) {
            setActiveSpectrum(spectrum);
        }
        onRemoveRequested: function(spectrum) { root.removeSpectrum(spectrum) }
    }
      ScanRemarks {
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(implicitHeight, side.height * 0.62)
        summary: root.scanSummary
        darkUi: root.darkUi
        onShowSpan: function(lo, hi) { viewController.showRange(lo, hi) }
        onOpenSettings: root.openSettings()
        onOpenDevice: root.openDevice()
      }
    }
    }
    // the buttons of the view stand in the top right corner of the plot
    ZoomPill {
        objectName: 'zoomPill'
        // under the strip of the TV channels: it covered the channels after 56
        y: { chart.plotArea.y; chart.height; channelLabels.width;
             return chart.mapToItem(root, 0, chart.plotArea.y).y + (root.tvPlan !== 'off' ? channelLabels.height : 0) + 8 }
        anchors { right: sidePanel.left; rightMargin: 24 }
        z: 6
        controller: viewController
        darkUi: root.darkUi
    }
}
