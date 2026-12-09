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
    radius: 4
    color: !control ? 'transparent' : control.down ? Qt.darker(colours.raised, 1.15)
           : on || control.hovered ? colours.raised : 'transparent'
    border.width: control && control.visualFocus ? 2 : 1
    border.color: !control ? colours.line : control.visualFocus || on ? colours.accent
                  : Qt.rgba(colours.outline.r, colours.outline.g, colours.outline.b, control.enabled ? 0.6 : 0.3)
}
