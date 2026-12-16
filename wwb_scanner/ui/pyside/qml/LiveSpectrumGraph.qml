import QtQuick 2.0
import QtCharts 2.13
import GraphUtils 1.0

Item {
    id: root

    property var graphParent
    property var mapper: modelMapper
    property alias series: modelMapper.series
    property alias name: graphData.name
    property var model: tblModel
    property alias minValue: graphData.minValue
    property alias maxValue: graphData.maxValue
    property alias spectrum: graphData.spectrum
    // V20.2: drawn on the graph by Graph.qml
    property alias lossBands: graphData.lossBands
    property alias imageMarks: graphData.imageMarks
    property alias productMarks: graphData.productMarks
    property alias unmeasurableBands: graphData.unmeasurableBands
    property alias spurMarks: graphData.spurMarks          // V20.9
    property alias spursCleaned: graphData.spursCleaned
    property alias scanner: graphData.scanner
    property real startedMs: 0
    property real durationS: 0
    onScannerChanged: {
        if (scanner)
            startedMs = Date.now();
        else if (startedMs > 0)
            durationS = (Date.now() - startedMs) / 1000;
    }
    property alias graphVisible: graphData.graphVisible
    property int index
    property alias color: graphData.color
    property bool seriesInitialized: false
    property bool selected: true
    property real seriesWidth: selected ? 2 : 1
    // what is drawn: the scan's own colour (stored with it, never changed here) only
    // when the highlight is off or the user has picked a colour for this scan
    property bool pinnedColor: false
    property bool removing: false        // set by Graph.removeSpectrum before the line leaves the chart
    readonly property bool highlight: !!graphParent && graphParent.highlightSelected === true
        && graphParent.selectedHidden !== true
    readonly property color drawColor: !highlight || pinnedColor ? color
        : selected ? (graphParent.darkUi ? "#38bdf8" : "#00668a")
                   : otherIsB ? (graphParent.darkUi ? "#a78bfa" : "#6b4bb8") : "#64748b"
    // the second of the other scans is the comparison trace B of the design system: violet and dashed
    readonly property bool otherIsB: {
        if (!graphParent || selected)
            return false;
        var list = graphParent.spectrumGraphs || [], rank = 0;
        for (var i = 0; i < list.length; i++) {
            var g = list[i];
            if (g && g !== root && !g.selected && g.index < root.index)
                rank++;
        }
        return rank === 1;
    }
    function applyStyle() {
        // only a real change, and never at the end of a scan that is being removed: a line changed after
        // it left the chart was drawn once more without a chart (V22.14, the program closed)
        if (!seriesInitialized || !series || root.removing)
            return;
        var want = highlight && !pinnedColor && otherIsB ? Qt.DashLine : Qt.SolidLine;
        if (series.style !== want)
            series.style = want;
    }
    onOtherIsBChanged: applyStyle()
    onHighlightChanged: applyStyle()
    onDrawColorChanged: {
        if (seriesInitialized && series && !root.removing)
            series.color = drawColor;
        applyStyle();
    }

    signal axisExtentsUpdate()
    signal seriesClicked(int index)


    onSeriesChanged: {
        if (series){
            series.name = root.name;
            series.width = root.seriesWidth;
            series.capStyle = Qt.FlatCap;      // cheaper to stroke than the default square ends, the same on a line of 1-2 px
            if (!root.seriesInitialized){
                root.color = series.color;
            }
            series.color = root.drawColor;
            root.seriesInitialized = true;
            root.applyStyle();
        }
    }

    Connections {
        target: root.graphParent
        function onActiveSpectrumChanged() {
            root.selected = !!root.graphParent.activeSpectrum && root.graphParent.activeSpectrum.index == root.index;
        }
    }

    Connections {
        target: root.series
        function onClicked() {
            root.seriesClicked(root.index);
        }
    }

    onNameChanged: {
        if (series){
            root.series.name = root.name;
        }
    }

    onSeriesWidthChanged: {
        if (root.series){
            root.series.width = root.seriesWidth;
        }
    }

    onGraphVisibleChanged: {
        if (!root.series){
            return;
        }
        root.series.visible = root.graphVisible;
    }

    onMinValueChanged: { axisExtentsUpdate() }
    onMaxValueChanged: { axisExtentsUpdate() }

    function setView(px, lo, hi){
        graphData.set_view(px, lo, hi);
    }

    function save_to_file(fileName){
        graphData.save_to_file(fileName);
    }

    function freeExportName(url){
        return graphData.freeExportName(url);
    }

    // The export window asks the data object through this item: every slot it calls is forwarded here
    // (V23.2 forgot wsmGapSummary: the export to WSM failed with a TypeError and wrote no file)
    function wsmGapSummary(){
        return graphData.wsmGapSummary();
    }

    function exportSummary(){
        return graphData.exportSummary();
    }

    function get_nearest_by_x(value){
        return graphData.get_nearest_by_x(value);
    }

    // the point the cursor reads: the highest one within ``reach`` MHz (Graph.qml, the crosshair)
    function get_peak_near(value, reach){
        return graphData.get_peak_near(value, reach);
    }

    GraphTableModel {
        id: tblModel
    }

    LiveSpectrumGraphData {
        id: graphData
        model: tblModel
        series: modelMapper.series
        mapper: modelMapper

        // V22.9: a scan that measured nothing leaves no empty entry behind
        // (removed a moment later, after the end of the scan has been handled)
        onScanEmpty: removeEmpty.start()

        onColorChanged: {
            if (root.series){
                if (root.series.color != root.drawColor){
                    root.series.color = root.drawColor;
                }
            }
        }
    }

    Timer {
        id: removeEmpty
        interval: 1000
        repeat: false
        onTriggered: {
            if (root.graphParent && !(root.scanner && root.scanner.running))
                root.graphParent.removeSpectrum(root);
        }
    }

    HXYModelMapper {
        id: modelMapper
        series: root.series
        model: tblModel
        xRow: 0
        yRow: 1
    }
}
