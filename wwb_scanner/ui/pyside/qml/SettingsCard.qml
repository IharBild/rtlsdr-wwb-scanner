import QtQuick 2.12
import QtQuick.Controls 2.12

// A block of the settings window (Stitch mockups): a title over its fields, a quiet line and 8 px corners
GroupBox {
    id: card
    Theme { id: colours; dark: card.palette.window.hslLightness < 0.5 }
    padding: 12
    topPadding: 36
    label: Label {
        x: 12
        y: 10
        width: card.width - 24
        text: card.title
        font.bold: true
        elide: Text.ElideRight
    }
    background: Rectangle {
        radius: 8
        color: colours.bg
        border.color: colours.line
    }
}
