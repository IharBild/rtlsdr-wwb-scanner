import QtQuick 2.12

// The colours of the window that have a meaning, one role each, for the dark
// and the light theme. The colours of the country rules stay in bands.py.
QtObject {
    property bool dark: true
    // window colours of the mockups
    readonly property color bg: dark ? "#0e1116" : "#ffffff"
    readonly property color panel: dark ? "#161b22" : "#efefef"
    readonly property color raised: dark ? "#1f2630" : "#e4e4e4"
    readonly property color text: dark ? "#e6edf3" : "#1e1e1e"
    readonly property color accent: dark ? "#4cc9f0" : "#0b7fae"
    // macOS has no family "monospace"
    readonly property string mono: Qt.fontFamilies().indexOf('JetBrains Mono') >= 0 ? 'JetBrains Mono'
        : (Qt.platform.os === 'macos' || Qt.platform.os === 'osx') ? 'Menlo' : 'monospace'
    readonly property color error: dark ? "#ff6b6b" : "#b3261e"
    readonly property color warning: dark ? "#f0b44c" : "#8a5a00"
    readonly property color ok: dark ? "#5fd07a" : "#1d8a3a"
    readonly property color muted: dark ? "#9aa7b4" : "#5b6068"
    readonly property color card: dark ? "#161b22" : "#ffffff"
    readonly property color line: dark ? "#2b3441" : "#d4d4d4"
    // text on a filled status colour
    readonly property color onTone: dark ? "#101214" : "#ffffff"
}
