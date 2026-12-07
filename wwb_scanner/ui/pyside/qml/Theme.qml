import QtQuick 2.12

// The colours of the window that have a meaning, one role each, for the dark
// and the light theme. The colours of the country rules stay in bands.py.
QtObject {
    property bool dark: true
    readonly property color error: "#ff6b6b"
    readonly property color warning: "#f0b44c"
    readonly property color ok: dark ? "#5fd07a" : "#1d8a3a"
    readonly property color muted: dark ? "#8a919b" : "#5b6068"
    readonly property color card: dark ? "#1d2126" : "#ffffff"
    readonly property color line: dark ? "#2d333a" : "#d4d4d4"
    // text on a filled status colour
    readonly property color onTone: dark ? "#101214" : "#ffffff"
}
