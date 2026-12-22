import QtQuick 2.12

// Audit 09.12.2026: the flat tool buttons of the top bar read as labels, and a
// switch that was off could not be told from text. An edge shows what can be
// pressed; a fill shows what is on.
Rectangle {
    property var control
    readonly property bool on: !!control && (control.checked || control.highlighted)
    Theme { id: colours; dark: !control || control.palette.window.hslLightness < 0.5 }
    implicitWidth: 32
    implicitHeight: 32
    radius: 6
    // the buttons of the mockups: the "high" surface and the quiet line; a switch that is on is the
    // secondary container with the accent line
    color: !control ? 'transparent' : control.down ? Qt.darker(colours.high, 1.15)
           : on ? colours.toggleOn : control.hovered ? Qt.lighter(colours.high, 1.12) : colours.high
    border.width: control && control.visualFocus ? 2 : 1
    border.color: !control ? colours.line : control.visualFocus || on ? colours.accent
                  : control.enabled ? colours.controlBorder : Qt.rgba(colours.line.r, colours.line.g, colours.line.b, 0.5)
}
