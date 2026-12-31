// Copyright (c) 2019 Matthew Reid. Changed since 2026-11-04 by IharBild and contributors, see CHANGELOG.md.
// SPDX-License-Identifier: GPL-2.0-only
import QtQuick 2.0
import WwbCompat 1.0

// V21.4: WwbFileDialog = the same dialog on Qt 5 and Qt 6 (qml/compat)
WwbFileDialog {
    id: root
    title: qsTr("Export scan")
    saveMode: true
    // The extension is added from the chosen filter (withExtension below),
    // so no defaultSuffix here.
    // all the formats; after the export window (ExportFormatDialog) only the chosen one, so that the
    // file dialog cannot contradict the choice
    readonly property var allFilters: [
        'Shure WWB CSV (*.csv)',
        'Sennheiser WSM CSV (*.csv)',
        'Shure WWB native (*.sdb2)',
        'Shure WWB 7 (*.sdb3)',
        'Shure WWB XML (*.sdb)',
        'Numpy Files (*.npz)',
    ]
    property string chosenFilter: ''
    property int levelOffset: 0       // from the format window
    nameFilters: chosenFilter !== '' ? [chosenFilter] : allFilters
    property var graphData

    // V21.4: a property, not a child item - the wrapped Qt 5 FileDialog has no
    // default property for children
    property var folderSettings: WwbSettings {
        category: 'Folder Preferences'
        property alias exportFolder: root.folder
    }

    // Name typed without our extension -> add the one of the chosen format
    // ("Shure WWB native (*.sdb2)" -> .sdb2). The file format is then chosen
    // by the extension in Python (save_to_file), as before V11.
    function withExtension(url, filt) {
        var s = String(url);
        var low = s.toLowerCase();
        var exts = ['.csv', '.sdb', '.sdb2', '.sdb3', '.npz'];
        for (var i = 0; i < exts.length; i++) {
            if (low.slice(-exts[i].length) === exts[i])
                return s;
        }
        var m = /\*\.(\w+)/.exec(filt);
        var ext = m ? '.' + m[1].toLowerCase() : '.csv';
        if (exts.indexOf(ext) < 0)
            ext = '.csv';
        return s + ext;
    }

    // a name for the dialog; no dots and no extension, both come with the format
    function suggestName(when, lo, hi) {
        var stamp = when > 0 ? Qt.formatDateTime(new Date(when * 1000), 'yyyy-MM-dd-HHmm') + '-' : '';
        return 'scan-' + stamp + Math.floor(lo) + '-' + Math.ceil(hi) + 'MHz';
    }
    function openFor(graph, when) {
        root.graphData = graph;
        if (graph)
            root.selectedFile = root.folder + '/' + suggestName(when, graph.minValue.x, graph.maxValue.x);
        root.open();
    }

    // Called on OK. Prints what it does to the console (lines "qml: export ...").
    // Uses only save_to_file(url) (the format travels in the address).
    function doExport(url, filt) {
        var f = (filt === undefined || filt === null) ? '' : String(filt);
        console.log('export dialog: file ' + url + ', format "' + f + '"');
        if (!root.graphData) {
            console.log('export: nothing to export (no scan in the graph)');
            return false;
        }
        var target = withExtension(url, f);
        if (target !== String(url)) {
            // the dialog asked about the name without our extension: a file
            // that has it is not overwritten
            target = String(root.graphData.freeExportName(target));
            console.log('export: extension added -> ' + target);
        }
        try {
            // V19.1: both CSV layouts end in .csv - the chosen filter decides.
            // The format travels in the address ("#wsm"): save_to_file(url)
            // is the one call that surely works from QML on the user's PC
            // (a separate set_export_format call was not seen there).
            var wsm = f.indexOf('WSM') >= 0;
            console.log('export: layout ' + (wsm ? 'Sennheiser WSM' : 'by extension'));
            // V23.2: WSM has no "not scanned" mark. A scan with gaps is written
            // with the gaps as OCCUPIED; the window shows which ranges and asks
            // first (main.qml), the status line alone is seen for seconds only.
            var gaps = wsm ? String(root.graphData.wsmGapSummary()) : '';
            if (gaps !== '') {
                console.log('export: WSM asks about gaps ' + gaps);
                root.gapsFound(target + '#wsm', gaps);
                return true;
            }
            writeFile(target + (wsm ? '#wsm' : ''));
            return true;
        } catch (e) {
            console.log('export FAILED in QML: ' + e);
        }
        return false;
    }

    // V23.2: asked in main.qml (a dialog cannot sit inside this file dialog)
    signal gapsFound(string target, string gaps)

    // The file is written here, after the question when there was one.
    function writeFile(target) {
        root.graphData.set_level_offset(root.levelOffset);
        root.graphData.save_to_file(Qt.resolvedUrl(target));
    }

    onAccepted: {
        doExport(root.fileUrl, root.filterText);
        root.close();
    }

    onRejected: {
        root.close();
    }

}
