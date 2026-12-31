// Copyright (c) 2019-2022 Matthew Reid. Changed since 2026-11-10 by IharBild and contributors, see CHANGELOG.md.
// SPDX-License-Identifier: GPL-2.0-only
import QtQuick 2.0
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import WwbCompat 1.0
import GraphUtils 1.0

Item {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    property var activeSpectrum
    property int activeIndex: -1
    property var spectrumGraphs: ({})
    property real now: 0
    property var aids: null
    property bool scanRunning: false
    property real scanProgress: 0
    // the scan that is being taken now: the newest one that has a scanner
    readonly property int liveIndex: {
        var found = -1;
        if (!root.scanRunning || listModel.count === 0)
            return found;
        for (var i = 0; i < listModel.count; i++){
            var sp = root.spectrumGraphs[listModel.get(i).graphIndex];
            if (sp && sp.scanner && listModel.get(i).graphIndex > found)
                found = listModel.get(i).graphIndex;
        }
        return found;
    }
    // the second line of a card: the range, and when it was measured (a file has no time)
    function metaOf(index, when){
        var sp = root.spectrumGraphs[index];
        if (!sp)
            return '';
        var lo = 0, hi = 0;
        var asked = root.aids && sp.spectrum ? root.aids.asked(sp.spectrum) : [];
        if (asked.length === 2){
            lo = asked[0]; hi = asked[1];
        } else {
            lo = sp.minValue.x; hi = sp.maxValue.x;
        }
        var parts = [];
        if (hi > lo)
            {
            // 0.5 MHz is not 1 MHz
            var mhz = function(f) { return Math.abs(f - Math.round(f)) < 0.05 ? Math.round(f) : f.toFixed(1); };
            parts.push(mhz(lo) + '\u2013' + mhz(hi));
        }
        if (when > 0)
            parts.push(Qt.formatDateTime(new Date(when * 1000), 'dd.MM HH:mm'));
        return parts.join(' \u00b7 ');
    }
    readonly property alias count: listModel.count
    function measuredAt(index){
        var graph = root.spectrumGraphs[index];
        return root.aids && graph && graph.spectrum ? root.aids.measuredAt(graph.spectrum) : 0;
    }
    AgeText { id: ages }

    signal addItem(var spectrum)
    signal selected(var spectrum, bool state)
    signal removeRequested(var spectrum)        // V20.7

    // V20.7: rows are found by the graph's index (rows go away on delete)
    function rowOf(index){
        for (var i = 0; i < listModel.count; i++){
            if (listModel.get(i).graphIndex == index)
                return i;
        }
        return -1;
    }
    function itemCount(){ return listModel.count; }
    function itemName(index){
        var r = rowOf(index);
        return r >= 0 ? listModel.get(r).name : '';
    }
    function removeItem(index){
        var r = rowOf(index);
        if (r >= 0)
            listModel.remove(r);
        delete root.spectrumGraphs[index];
    }
    function renameItem(index, name){
        var spectrum = root.spectrumGraphs[index];
        name = (name || '').trim();
        if (!spectrum || !name)
            return false;
        spectrum.name = name;
        return true;
    }

    onActiveSpectrumChanged: {
        if (root.activeSpectrum){
            root.activeIndex = root.activeSpectrum.index;
        }
    }

    onAddItem: function(spectrum) {
        var index = spectrum.index;
        root.spectrumGraphs[index] = spectrum;
        var data = {
            'graphIndex':index,      // V22.14 (qml-01): 'index' is the row number
            'name':spectrum.name,
            'color':spectrum.drawColor,
            'when':0,
            'meta':'',
        };
        listModel.append(data);
        // the time is known once the points are there
        var stamp = function(){
            var r = root.rowOf(index);
            if (r >= 0) {
                listModel.get(r).when = root.measuredAt(index);
                listModel.get(r).meta = root.metaOf(index, listModel.get(r).when);
            }
        };
        spectrum.onMaxValueChanged.connect(stamp);
        Qt.callLater(stamp);
        spectrum.onNameChanged.connect(function(){
            var r = root.rowOf(index);
            if (r >= 0)
                listModel.get(r).name = spectrum.name;
        });
        spectrum.onDrawColorChanged.connect(function(){
            var r = root.rowOf(index);
            if (r >= 0)
                listModel.get(r).color = spectrum.drawColor;
        });
    }

    ListModel {
        id: listModel
        dynamicRoles: true
    }

    Label { textFormat: Text.PlainText
        id: title
        objectName: 'scanListTitle'
        text: qsTr("Scans")
        font.bold: true
        leftPadding: 4
    }
    Label { textFormat: Text.PlainText
        objectName: 'scanListCount'
        visible: title.visible
        anchors { right: parent.right; rightMargin: 8; baseline: title.baseline }
        text: qsTr("total: %1").arg(listModel.count)
        font.pointSize: tsz.pt(9)
        opacity: 0.7
    }

    Rectangle {
        objectName: 'scanListEmpty'
        visible: listModel.count === 0
        anchors { left: parent.left; right: parent.right; top: title.bottom; topMargin: 8 }
        height: emptyText.implicitHeight + 32
        radius: 8
        color: 'transparent'
        border.color: Qt.rgba(root.palette.text.r, root.palette.text.g, root.palette.text.b, 0.2)
        Label { textFormat: Text.PlainText
            id: emptyText
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 16 }
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            font.pointSize: tsz.pt(9)
            opacity: 0.75
            text: qsTr("No scans yet. After the first scan it appears here, for comparison and export.")
        }
    }

    ListView {
        id: listView
        anchors.fill: parent
        anchors.topMargin: title.visible ? title.implicitHeight + 4 : 0
        clip: true
        model: listModel

        spacing: 4
        contentWidth: listView.width

        ButtonGroup {
            id: btnGroup

            onClicked: function(button) {
                var spectrum = root.spectrumGraphs[button.itemIndex];
                if (spectrum.index == root.activeIndex){
                    return;
                }
                root.selected(spectrum, true);
            }
        }

        delegate: ChartSelectDelegate {
            ButtonGroup.group: btnGroup
            text: name
            itemIndex: graphIndex
            itemName: name
            itemColor: color
            age: ages.of(when, root.now)
            meta: model.meta
            live: root.liveIndex === graphIndex
            progress: root.scanProgress
            checked: root.activeIndex == graphIndex
            graphVisible: root.spectrumGraphs[itemIndex].graphVisible
            width: listView.contentWidth
            onColorButtonPressed: function(itemIndex) {
                var spectrum = root.spectrumGraphs[itemIndex];
                colorDialog.activate(spectrum);
            }
            onVisibleCheckBoxPressed: function(itemIndex, state) {
                root.spectrumGraphs[itemIndex].graphVisible = state;
            }
            onRenameRequested: function(itemIndex) { renameDialog.ask(itemIndex) }
            onDeleteRequested: function(itemIndex) { deleteDialog.ask(itemIndex) }
        }
    }

    AppDialog {
        id: renameDialog
        objectName: 'renameScanDialog'
        property int itemIndex: -1
        title: qsTr("Rename scan")
        modal: true
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 420
        footer: ButtonBox {}
        standardButtons: Dialog.Ok | Dialog.Cancel
        function ask(index){
            var spectrum = root.spectrumGraphs[index];
            if (!spectrum)
                return;
            renameDialog.itemIndex = index;
            nameField.text = spectrum.name;
            renameDialog.open();
            nameField.selectAll();
            nameField.forceActiveFocus();
        }
        ColumnLayout {
            width: parent.width
            Label { textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                font.pointSize: tsz.pt(9)
                opacity: 0.85
                text: qsTr("For example the time, the place or \"mics on\" / \"mics off\".")
            }
            TextField {
                id: nameField
                objectName: 'renameScanField'
                Layout.fillWidth: true
                selectByMouse: true
                onAccepted: renameDialog.accept()
            }
        }
        onAccepted: root.renameItem(renameDialog.itemIndex, nameField.text)
    }

    AppDialog {
        id: deleteDialog
        objectName: 'deleteScanDialog'
        property int itemIndex: -1
        title: qsTr("Delete scan")
        modal: true
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 420
        footer: ButtonBox {}
        standardButtons: Dialog.Yes | Dialog.Cancel
        function ask(index){
            var spectrum = root.spectrumGraphs[index];
            if (!spectrum)
                return;
            deleteDialog.itemIndex = index;
            var running = !!(spectrum.scanner && spectrum.scanner.running);
            deleteDialog.standardButtons = running ? Dialog.Cancel : (Dialog.Yes | Dialog.Cancel);
            deleteLbl.text = running ? qsTr("This scan is running: stop it first.") :
                qsTr("Remove \"%1\" from the graph? A scan that was not exported to a file is lost.").arg(spectrum.name);
            deleteDialog.open();
        }
        Label { textFormat: Text.PlainText
            id: deleteLbl
            width: parent.width
            wrapMode: Text.Wrap
        }
        onAccepted: {
            var spectrum = root.spectrumGraphs[deleteDialog.itemIndex];
            if (spectrum)
                root.removeRequested(spectrum);
        }
    }

    Loader {
        id: colorDialog
        sourceComponent: Component { WwbColorDialog {} }
        property var spectrum
        property color color
        active: false

        function activate(spectrum){
            colorDialog.spectrum = spectrum;
            colorDialog.color = spectrum.color;
            colorDialog.active = true;
        }

        function close(){
            var dlg = colorDialog.item;
            if (dlg){
                dlg.close();
            }
            colorDialog.spectrum = null;
            colorDialog.active = false;
        }

        onItemChanged: {
            var dlg = item;
            if (dlg){
                dlg.color = colorDialog.color;
                dlg.open();
            }
        }

        Connections {
            target: colorDialog.item
            function onAccepted() {
                var dlg = colorDialog.item;
                colorDialog.spectrum.color = dlg.color;
                colorDialog.spectrum.pinnedColor = true;
                dlg.close();
                colorDialog.close();
            }
            function onRejected() {
                var dlg = colorDialog.item;
                dlg.close();
                colorDialog.close();
            }
        }
    }
}
