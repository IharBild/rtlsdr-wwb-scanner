import QtQuick 2.12

// The default action of a dialog, filled as Start is. Fusion lightens
// palette.button (white on it fell to 2.1:1), so the colour is drawn.
Rectangle {
    property var control
    implicitWidth: 80
    implicitHeight: 32
    radius: 4
    color: control && control.down ? Qt.darker("#1f6feb", 1.25) : "#1f6feb"
    border.width: control && control.visualFocus ? 2 : 0
    border.color: "#ffffff"
}
