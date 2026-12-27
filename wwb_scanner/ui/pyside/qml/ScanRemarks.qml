import QtQuick 2.12
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11
import GraphUtils 1.0

// what to check in the selected scan, one card a remark, with what to do
Item {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    objectName: 'scanRemarks'
    property var summary: null
    property bool darkUi: true
    signal showSpan(real lo, real hi)
    signal openSettings()
    // the overload is cured at the receiver: the gain is set in the device settings
    signal openDevice()

    readonly property var remarks: summary ? summary.remarks : []
    readonly property var cards: remarks.filter(function(r) { return r.level !== 'info' })
    readonly property var notes: remarks.filter(function(r) { return r.level === 'info' })

    visible: remarks.length > 0
    implicitHeight: visible ? column.implicitHeight + 8 : 0

    function where(r) {
        var list = r.spans.length ? r.spans.map(function(s) {
                       var a = s[0].toFixed(1), b = s[1].toFixed(1);
                       return a === b ? a : a + '-' + b })
                                  : r.freqs.map(function(f) { return f.toFixed(3) });
        var text = list.slice(0, 3).join(', ');
        if (list.length > 3)
            text += ' ' + qsTr("(+%1 more)").arg(list.length - 3);
        return text;
    }
    function title(r) {
        switch (r.kind) {
        case 'not_measured': return qsTr("Not measured");
        case 'unmeasurable': return qsTr("Overload");
        case 'overload': return qsTr("Overload");
        case 'overload_direct': return qsTr("Overload");
        case 'deaf': return qsTr("Lost sensitivity");
        case 'images': return qsTr("Possible images");
        case 'images_hidden': return qsTr("Images replaced");
        case 'products': return qsTr("Possible dongle products");
        case 'one_tile': return qsTr("Seen by one tile only");
        case 'floor': return qsTr("Floor not levelled");
        case 'hf': return qsTr("Own lines below 31 MHz stay");
        case 'own_not_hidden': return qsTr("Own lines of the receiver stay");
        case 'model': return qsTr("This dongle");
        case 'not_stitched': return qsTr("Floor step");
        case 'rate': return qsTr("Sample rate");
        }
        return r.kind;
    }
    function body(r) {
        switch (r.kind) {
        case 'not_measured': return qsTr("%1 MHz. Treat these parts as occupied.").arg(where(r));
        case 'unmeasurable': return qsTr("The dongle clipped at %1 MHz even with less gain. Move the antenna away from the transmitters.").arg(where(r));
        case 'overload': return qsTr("The receiver clipped at %1 MHz. The levels there are kept as measured and may be wrong. Lower the gain or move the antenna away from the transmitters.").arg(where(r));
        case 'overload_direct': return qsTr("The receiver clipped at %1 MHz. This dongle reads there in direct sampling: the gain setting has no effect. The levels may be wrong. Move the antenna away from the transmitters.").arg(where(r));
        case 'deaf': return qsTr("Up to %1 dB less at %2 MHz: weak signals there are not seen.").arg(Math.round(r.db)).arg(where(r));
        case 'images': return qsTr("Copies of strong signals may show at %1 MHz.").arg(where(r));
        case 'images_hidden': return qsTr("Replaced by the floor at %1 MHz: a weak signal there is not seen.").arg(where(r));
        case 'products': return qsTr("%1 MHz may come from the dongle, not from the air.").arg(where(r));
        case 'one_tile': return qsTr("%1 MHz: possibly made by the dongle.").arg(where(r));
        case 'hf': return qsTr("No calibration from 0.5 MHz for this gain.");
        case 'own_not_hidden': return qsTr("No floor calibration for these settings: lines the receiver makes itself are not hidden and look like transmitters.");
        case 'weak': return qsTr("Sensitivity down %1 dB at %2 MHz").arg(Math.round(r.db)).arg(where(r));
        case 'kept': return qsTr("Kept on the dongle's own frequencies, may be transmitters: %1 MHz").arg(where(r));
        case 'hidden': return qsTr("Own lines of the dongle hidden: %1").arg(r.count);
        case 'stitched': return qsTr("Floor stitched at %1 MHz (more gain there): levels read up to %2 dB higher").arg(where(r)).arg(r.db.toFixed(1));
        case 'not_stitched': return qsTr("More gain at %1 MHz: the floor there is lower, levels are true. %2").arg(where(r)).arg(r.text);
        }
        return r.text;
    }

    Theme { id: colours; dark: root.darkUi }

    ScrollView {
        id: scroll
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true
        ColumnLayout {
            id: column
            width: scroll.availableWidth
            spacing: 6
            RowLayout {
                visible: root.cards.length > 0
                Layout.leftMargin: 4
                spacing: 8
                Label { textFormat: Text.PlainText
                    text: qsTr("To check")
                    font.bold: true
                }
                // how many cards (Stitch mockups, 13.12.2026)
                Rectangle {
                    objectName: 'remarksCountBadge'
                    readonly property string count: String(root.cards.length)
                    implicitWidth: Math.max(20, countText.implicitWidth + 10)
                    implicitHeight: 20
                    radius: 10
                    color: colours.warning
                    Label { textFormat: Text.PlainText
                        id: countText
                        objectName: 'remarksCount'
                        anchors.centerIn: parent
                        text: parent.count
                        font.pointSize: tsz.pt(9)
                        font.bold: true
                        color: colours.onTone
                    }
                }
            }
            Repeater {
                model: root.cards
                Rectangle {
                    id: card
                    objectName: 'remarkCard_' + modelData.kind
                    property var remark: modelData
                    property int next: 0
                    readonly property var places: remark.spans.length ? remark.spans
                        : remark.freqs.map(function(f) { return [f, f] })
                    Layout.fillWidth: true
                    implicitHeight: inner.implicitHeight + 14
                    radius: 6
                    color: colours.card
                    border.color: colours.line
                    Rectangle {
                        width: 3; radius: 1
                        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 4 }
                        color: card.remark.level === 'error' ? colours.error : colours.warning
                    }
                    ColumnLayout {
                        id: inner
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 7; leftMargin: 14 }
                        spacing: 2
                        Label { textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: root.title(card.remark)
                            font.bold: true
                            font.pointSize: tsz.pt(9)
                            wrapMode: Text.Wrap
                        }
                        Label { textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: root.body(card.remark)
                            font.pointSize: tsz.pt(9)
                            opacity: 0.85
                            wrapMode: Text.Wrap
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 4
                            ToolButton {
                                objectName: 'remarkAction_' + card.remark.kind
                                readonly property bool calibration: card.remark.kind === 'floor' || card.remark.kind === 'hf' || card.remark.kind === 'own_not_hidden'
                                visible: calibration || card.places.length > 0
                                text: calibration ? qsTr("Scan settings")
                                      : card.places.length > 1 && card.next > 0
                                        ? qsTr("Show next (%1 of %2)").arg(card.next % card.places.length + 1).arg(card.places.length)
                                        : qsTr("Show on graph")
                                font.pointSize: tsz.pt(9)
                                onClicked: {
                                    if (calibration) {
                                        root.openSettings();
                                        return;
                                    }
                                    var s = card.places[card.next % card.places.length];
                                    card.next += 1;
                                    root.showSpan(s[0], s[1]);
                                }
                            }
                            // the way on for an overload: lower the gain (the receiver's settings)
                            // the sample rate is set in the same place as the gain
                            ToolButton {
                                objectName: 'remarkDevice_' + card.remark.kind
                                visible: card.remark.kind === 'rate'
                                text: qsTr("Receiver settings")
                                font.pointSize: tsz.pt(9)
                                onClicked: root.openDevice()
                            }
                            ToolButton {
                                objectName: 'remarkGain_' + card.remark.kind
                                visible: card.remark.kind === 'unmeasurable' || card.remark.kind === 'overload'
                                text: qsTr("Gain settings")
                                font.pointSize: tsz.pt(9)
                                onClicked: root.openDevice()
                            }
                        }
                    }
                }
            }
            // the notes (nothing to do about them) in a quiet card of their own, as a block of the column
            Rectangle {
                visible: root.notes.length > 0
                Layout.fillWidth: true
                implicitHeight: noteColumn.implicitHeight + 16
                radius: 8
                color: colours.raised
                border.color: colours.line
                ColumnLayout {
                    id: noteColumn
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
                    spacing: 6
                    Label { textFormat: Text.PlainText
                        text: qsTr("Notes")
                        font.bold: true
                        font.pointSize: tsz.pt(9)
                    }
                    Repeater {
                        model: root.notes
                        Label { textFormat: Text.PlainText
                            objectName: 'remarkNote_' + modelData.kind
                            Layout.fillWidth: true
                            text: root.body(modelData)
                            font.pointSize: tsz.pt(9)
                            opacity: 0.85
                            wrapMode: Text.Wrap
                        }
                    }
                }
            }
        }
    }
}
