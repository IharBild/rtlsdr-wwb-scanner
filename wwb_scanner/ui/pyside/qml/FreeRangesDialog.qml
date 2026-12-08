import QtQuick 2.0
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12

// Bands > Free ranges: a threshold on the graph and what stays under it.
// Not modal: the line on the graph is looked at while the number is changed.
Dialog {
    id: root
    property var aids
    property var settings
    property var spectrumGraph          // the scan chosen on the graph
    property bool scanRunning: false
    property string uiLanguage: ''
    property real threshold: 0
    property bool hasThreshold: false
    property string reportText: ''
    property var spans: []              // [[lo, hi]] MHz, painted on the graph
    property var scan: spectrumGraph ? spectrumGraph.spectrum : null

    title: qsTr("Free ranges")
    modal: false
    closePolicy: Popup.CloseOnEscape
    parent: Overlay.overlay
    width: Math.min(400, parent ? parent.width - 20 : 400)
    height: Math.min(440, parent ? parent.height - 20 : 440)
    x: parent ? parent.width - width - 10 : 0
    y: parent ? parent.height - height - 10 : 0

    function suggest() {
        var t = scan ? aids.suggestThreshold(scan) : null;
        hasThreshold = t !== null && t !== undefined;
        if (hasThreshold) {
            threshold = Math.round(t);
            levelBox.value = threshold;
        }
        refresh();
    }
    function setThreshold(value) {
        threshold = value;
        levelBox.value = value;
        hasThreshold = true;
        refresh();
    }
    function refresh() {
        if (!opened && !visible)
            return;
        if (scanRunning) {
            reportText = qsTr("A scan is running: the list comes when it ends.");
            spans = [];
            return;
        }
        reportText = aids.report(scan, threshold, widthBox.value, settings.country, settings.own);
        spans = hasThreshold ? aids.freeSpans(scan, threshold, widthBox.value, settings.country) : [];
    }

    onOpened: suggest()
    onScanChanged: if (visible) suggest()
    onScanRunningChanged: if (visible) { if (scanRunning) refresh(); else suggest(); }
    onUiLanguageChanged: refresh()
    Connections {
        target: root.settings
        function onCountryChanged() { root.refresh() }
        function onOwnChanged() { root.refresh() }
    }

    ColumnLayout {
        anchors.fill: parent
        GridLayout {
            columns: 3
            Label { text: qsTr("Threshold, dBFS/Hz:") }
            SpinBox {
                id: levelBox
                objectName: 'thresholdBox'
                from: -250
                to: 50
                editable: true
                onValueModified: root.setThreshold(value)
            }
            Button {
                text: qsTr("Suggest")
                onClicked: root.suggest()
            }
            Label { text: qsTr("Narrowest range, kHz:") }
            SpinBox {
                id: widthBox
                from: 25
                to: 20000
                stepSize: 25
                value: 200
                editable: true
                onValueModified: root.refresh()
            }
        }
        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            TextArea {
                objectName: 'freeReport'
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                text: root.reportText
            }
        }
        RowLayout {
            Item { Layout.fillWidth: true }
            Button {
                text: qsTr("Copy")
                onClicked: root.aids.copy(root.reportText)
            }
            Button {
                text: qsTr("Close")
                onClicked: root.close()
            }
        }
    }
}
