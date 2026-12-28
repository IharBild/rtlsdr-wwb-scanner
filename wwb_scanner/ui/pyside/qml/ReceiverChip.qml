import QtQuick 2.12
import QtQuick.Controls 2.12
import GraphUtils 1.0

// The receiver in the status bar: its name, the sample rate and the gain, one click from the
// device settings (Stitch mockups of 13.12.2026). The gain arrives as ready text from the profile
// of the receiver, with ITS unit: an index for the Airspy, dB for the RTL-SDR. A unit is never
// written here: an index is not a dB value.
ToolButton {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    objectName: 'receiverChip'
    property string name: ''
    property real rateKhz: 0
    property string gain: ''
    property bool darkUi: true
    property bool busy: false       // a scan is running on this receiver: the chip is lit (mockup)

    readonly property var parts: {
        var p = [root.name];
        if (root.rateKhz > 0)
            p.push(qsTr("%1 kHz").arg(Math.round(root.rateKhz)));
        if (root.gain !== '')
            p.push(root.gain);
        return p;
    }
    text: root.name === '' ? qsTr("No receiver found yet") : root.parts.join(' · ')

    font.pixelSize: tsz.pt(12)
    font.family: colours.mono
    implicitHeight: 26
    hoverEnabled: true
    Accessible.name: qsTr("Receiver and gain: %1").arg(root.text)
    ToolTip.visible: hovered
    ToolTip.delay: 500
    ToolTip.text: qsTr("Receiver and gain. Click to open the device settings.")
    Theme { id: colours; dark: root.darkUi }

    contentItem: Row {
        spacing: 8
        leftPadding: 4
        rightPadding: 4
        // a dot: the receiver is there or it is not
        Rectangle {
            width: 8; height: 8; radius: 4
            anchors.verticalCenter: parent.verticalCenter
            color: root.name === '' ? colours.warning : colours.ok
        }
        Label { textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            text: root.text
            font: root.font
            color: colours.text
            elide: Text.ElideRight
        }
    }
    background: Rectangle {
        radius: 4
        color: root.busy ? colours.toggleOn : root.hovered ? colours.high : colours.raised
        border.color: root.busy ? colours.accent : colours.line
    }
}
