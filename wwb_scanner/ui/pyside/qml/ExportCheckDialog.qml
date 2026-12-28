import QtQuick 2.12
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11

// UX research 07.12.2026 (R1): a scan with remarks must not leave for WWB or
// WSM unseen. Asked before the file dialog, only when there is something to
// say: a part not measured, a remark to check, or a scan older than a day.
AppDialog {
    id: root
    objectName: 'exportCheckDialog'
    property var summary: null
    property real now: 0
    property bool darkUi: true

    readonly property var cards: summary && summary.remarks
        ? summary.remarks.filter(function(r) { return r.level !== 'info' }) : []
    readonly property bool outdated: !!summary && summary.when > 0 && now - summary.when > 86400
    // an imported file only has its gaps checked; "clean" and "empty" need no question
    readonly property int shown: cardRepeater.count        // cards in the list
    readonly property bool needed: !!summary && summary.state !== 'empty' && (cards.length > 0 || outdated)

    title: qsTr("Check before export")
    // `focus: true` in the footer is not enough for a popup: a space at once exported (W-4)
    onOpened: backButton.forceActiveFocus()
    modal: true
    anchors.centerIn: Overlay.overlay
    width: Math.min(560, (parent ? parent.width : 600) - 40)

    // titles and texts of the remarks are those of the cards beside the graph
    ScanRemarks { id: texts; visible: false; summary: root.summary; darkUi: root.darkUi }
    Theme { id: colours; dark: root.darkUi }

    contentItem: ScrollView {
        id: scroll
        contentWidth: availableWidth
        implicitHeight: Math.min(column.implicitHeight, 320)
        clip: true
        ColumnLayout {
            id: column
            width: scroll.availableWidth
            spacing: 8
            Label { textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: qsTr("The file will hold the scan as it is. What to check first:")
            }
            Repeater {
                id: cardRepeater
                model: root.cards
                Rectangle {
                    objectName: 'exportCheck_' + modelData.kind
                    Layout.fillWidth: true
                    implicitHeight: inner.implicitHeight + 12
                    radius: 6
                    color: colours.card
                    border.color: colours.line
                    Rectangle {
                        width: 3; radius: 1
                        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 4 }
                        color: modelData.level === 'error' ? colours.error : colours.warning
                    }
                    ColumnLayout {
                        id: inner
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 6; leftMargin: 14 }
                        spacing: 2
                        Label { textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: texts.title(modelData)
                            font.bold: true
                            wrapMode: Text.Wrap
                        }
                        Label { textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: texts.body(modelData)
                            opacity: 0.85
                            wrapMode: Text.Wrap
                        }
                    }
                }
            }
            Label { textFormat: Text.PlainText
                objectName: 'exportCheckOutdated'
                visible: root.outdated
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                color: colours.warning
                text: qsTr("The scan is older than a day: the air may have changed since.")
            }
        }
    }

    // the safe answer is the one with the focus
    footer: ButtonBox {
        Button {
            id: backButton
            objectName: 'exportCheckBack'
            text: qsTr("Back to the scan")
            highlighted: true
            focus: true
            DialogButtonBox.buttonRole: DialogButtonBox.RejectRole
        }
        Button {
            objectName: 'exportCheckGo'
            text: qsTr("Export anyway")
            DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole
        }
    }
}
