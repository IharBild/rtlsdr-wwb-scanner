// Copyright (c) 2019-2022 Matthew Reid. Changed since 2026-11-02 by IharBild and contributors, see CHANGELOG.md.
// SPDX-License-Identifier: GPL-2.0-only
import QtQuick 2.0
import GraphUtils 1.0

Item {
    id: root

    property var graphParent
    property PlotSeries series
    property alias name: graphData.name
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
    property alias intermittentMarks: graphData.intermittentMarks   // V23.6 item 3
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
    property bool removing: false        // set by Graph.removeSpectrum before the line leaves the plot
    readonly property bool highlight: !!graphParent && graphParent.highlightSelected === true
        && graphParent.selectedHidden !== true
    // V23.6 (UX-6): a line that is not selected keeps its own colour, only weaker, so two of them still differ
    function dimmed(c, dark) { return Qt.rgba(c.r, c.g, c.b, dark ? 0.6 : 0.7) }
    readonly property color drawColor: !highlight || pinnedColor ? color
        : selected ? (graphParent.darkUi ? "#38bdf8" : "#00668a")
                   : dimmed(color, graphParent.darkUi)
    onDrawColorChanged: {
        if (seriesInitialized && series && !root.removing)
            series.color = drawColor;
    }

    signal axisExtentsUpdate()
    signal seriesClicked(int index)


    onSeriesChanged: {
        if (series){
            series.name = root.name;
            series.width = root.seriesWidth;
            if (!root.seriesInitialized){
                root.color = series.color;
            }
            series.color = root.drawColor;
            root.seriesInitialized = true;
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
        axisExtentsUpdate();
    }

    onMinValueChanged: { axisExtentsUpdate() }
    onMaxValueChanged: { axisExtentsUpdate() }

    function setView(px, lo, hi){
        graphData.set_view(px, lo, hi);
    }

    function set_level_offset(value){
        graphData.set_level_offset(value);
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
    function measured_at(value){ return graphData.measured_at(value); }

    // V23.6: the highest single-tile reading of the point under the cursor (x) and its gain over the point (y; < 0: none)
    // V23.6 (UX-2): the peak table, the next peak and the cursor keys read the points of the scan
    function floor_level(){ return graphData ? graphData.floor_level() : -1000; }
    function step_from(f, direction, minStep){ return graphData.step_from(f, direction, minStep); }
    function next_peak_from(f, direction){ return graphData.next_peak_from(f, direction); }
    function narrow_candidates(marks){ return graphData.narrow_candidates(marks); }   // V23.6
    function peak_table(count){ return graphData.peak_table(count); }
    function copy_peaks_csv(count){ return graphData.copy_peaks_csv(count); }
    function tile_peak_gain(value){
        return graphData.tile_peak_gain(value);
    }

    LiveSpectrumGraphData {
        id: graphData
        series: root.series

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
}
