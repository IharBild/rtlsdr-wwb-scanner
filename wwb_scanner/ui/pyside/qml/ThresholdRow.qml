import QtQuick 2.12
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11
import GraphUtils 1.0

// A line (or the end of the line of the verdict) above the graph for the threshold of Bands > Free ranges: the level, and how
// much of the range is free under it. It stays while the scan is looked at (Stitch mockups,
// stage 5); Edit opens the window of the free ranges, the cross takes the threshold off.
Item {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    objectName: 'thresholdRow'
    property real level: 0
    property real freeMhz: -1           // below 0: not known (a scan is running)
    property bool darkUi: true
    signal edit()
    signal hide()

    // what the row takes with its two 16 px edges
    readonly property real contentWidth: 16 + 8 + 8 + Math.ceil(label.implicitWidth) + 8
                                         + Math.ceil(editButton.implicitWidth) + 8 + 24 + 16
                                         + 8        // the layout rounds each part: without it the last digits were cut
    visible: false
    implicitHeight: visible ? 32 : 0
    height: implicitHeight
    Theme { id: colours; dark: root.darkUi }

    function widthText(mhz) {
        return mhz >= 10 ? Math.round(mhz).toString() : mhz.toFixed(1);
    }

    RowLayout {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        spacing: 8
        Rectangle { width: 8; height: 8; radius: 4; color: colours.threshold }
        Label { textFormat: Text.PlainText
            id: label
            objectName: 'thresholdText'
            text: qsTr("Threshold %1 dBFS/Hz").arg(root.level.toFixed(0))
                  + (root.freeMhz >= 0 ? ' · ' + qsTr("free: %1 MHz").arg(root.widthText(root.freeMhz)) : '')
            font.family: colours.mono
            font.pointSize: tsz.pt(9)
            color: colours.threshold
            elide: Text.ElideRight
            Layout.fillWidth: true
            Layout.maximumWidth: implicitWidth + 1
        }
        Button {
            id: editButton
            objectName: 'thresholdEdit'
            text: qsTr("Edit")
            flat: true
            implicitHeight: 24
            background: ButtonOutline { control: parent }
            onClicked: root.edit()
        }
        Button {
            objectName: 'thresholdHide'
            text: '✕'
            flat: true
            implicitWidth: 24
            implicitHeight: 24
            Accessible.name: qsTr("Hide the threshold")
            ToolTip.visible: hovered
            ToolTip.text: qsTr("Hide the threshold")
            background: ButtonOutline { control: parent }
            onClicked: root.hide()
        }
        Item { Layout.fillWidth: true }
    }
}
