import QtQuick 2.12
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11
import GraphUtils 1.0

// One format of the export window: a card with a radio mark, the name, the extension, one line about it
RadioButton {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: card
    property bool darkUi: true
    property string chosen: ''
    signal picked(string filter)
    property var fmt
    objectName: 'exportFormat_' + fmt.key
    Layout.fillWidth: true
    checked: card.chosen === fmt.filter
    onClicked: card.picked(fmt.filter)
    Accessible.name: fmt.name + ' ' + fmt.ext + '. ' + fmt.note
    implicitHeight: 56
    // A fixed number: the note is as wide as the card, so the width of the content followed the card and
    // the card followed its content, 4 px wider every time. In the languages whose note needs two lines
    // that never settled: the cards fell on one another and left the window (17.12.2026).
    implicitWidth: 240
    indicator: Rectangle {
        x: 10; y: (card.height - height) / 2
        width: 16; height: 16; radius: 8
        color: 'transparent'
        border.color: card.checked ? colours.accent : colours.outline
        border.width: 2
        Rectangle {
            anchors.centerIn: parent
            width: 8; height: 8; radius: 4
            color: colours.accent
            visible: card.checked
        }
    }
    contentItem: Column {
        leftPadding: 36
        topPadding: 8
        spacing: 2
        clip: true
        Row {
            spacing: 8
            Label { textFormat: Text.PlainText; text: card.fmt.name; font.bold: true; anchors.verticalCenter: parent.verticalCenter }
            Label { textFormat: Text.PlainText
                text: card.fmt.ext
                font.family: colours.mono
                font.pointSize: tsz.pt(9)
                color: colours.muted
                anchors.verticalCenter: parent.verticalCenter
            }
            Rectangle {
                visible: card.fmt.recommended
                objectName: 'exportRecommendedBadge'
                width: tag.implicitWidth + 12; height: 18; radius: 9
                color: colours.accent
                Label { textFormat: Text.PlainText
                    id: tag
                    objectName: card.fmt.recommended ? 'exportRecommended' : ''
                    anchors.centerIn: parent
                    text: qsTr("recommended")
                    font.pointSize: tsz.pt(9)
                    font.bold: true
                    color: colours.onTone
                }
            }
        }
        Label { textFormat: Text.PlainText
            text: card.fmt.note
            width: card.width - 44
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
            font.pointSize: tsz.pt(9)
            color: colours.muted
        }
    }
    background: Rectangle {
        radius: 8
        color: card.checked ? Qt.rgba(colours.accent.r, colours.accent.g, colours.accent.b, 0.12)
                            : (card.hovered ? colours.raised : colours.card)
        border.color: card.checked ? colours.accent : colours.line
        border.width: card.checked ? 2 : 1
    }
    Theme { id: colours; dark: card.darkUi }
}
