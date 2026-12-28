import QtQuick 2.12
import QtQuick.Controls 2.12
import GraphUtils 1.0

// A block of the settings window (Stitch mockups): a title over its fields, a quiet line and 8 px corners
GroupBox {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: card
    Theme { id: colours; dark: card.palette.window.hslLightness < 0.5 }
    padding: 12
    topPadding: 36
    property string note            // quiet text at the right end of the title line
    property alias noteName: noteLbl.objectName
    label: Item {
        x: 12
        y: 10
        width: card.width - 24
        implicitHeight: titleLbl.implicitHeight
        Label { textFormat: Text.PlainText
            id: titleLbl
            width: Math.min(implicitWidth, parent.width)
            text: card.title
            font.bold: true
            elide: Text.ElideRight
        }
        Label { textFormat: Text.PlainText
            id: noteLbl
            anchors { right: parent.right; left: titleLbl.right; leftMargin: 12; baseline: titleLbl.baseline }
            horizontalAlignment: Text.AlignRight
            text: card.note
            color: colours.muted
            font.pointSize: tsz.pt(9)
            elide: Text.ElideMiddle
        }
    }
    background: Rectangle {
        radius: 8
        color: colours.bg
        border.color: colours.line
    }
}
