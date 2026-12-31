import QtQuick 2.12

// The frame of a field: without it a field was 1.04 : 1 against the face of the window and could not be seen
// (audit of the windows 27.12.2026, D8; WCAG 1.4.11 asks for 3 : 1)
Rectangle {
    property var field          // the control this is the background of
    objectName: 'fieldFrame'
    implicitWidth: 120
    implicitHeight: 30
    Theme { id: colours; dark: field.palette.window.hslLightness < 0.5 }
    color: field.palette.base
    radius: 4
    border.width: 1
    border.color: field.activeFocus ? field.palette.highlight : colours.controlBorder
}
