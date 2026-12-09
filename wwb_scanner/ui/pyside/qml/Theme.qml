import QtQuick 2.12

// The colours of the window that have a meaning, one role each, for the dark
// and the light theme. The colours of the country rules stay in bands.py.
QtObject {
    property bool dark: true
    // The layout grid: 8 px for the placing of everything, 4 px for what is
    // inside a control (Material 8/4 dp, Fluent 4 px units, Azure DevOps 4 px).
    // Every size and gap in the window is a multiple of these.
    readonly property int half: 4
    readonly property int unit: 8
    readonly property int gap: 8            // between neighbours (buttons, fields)
    readonly property int margin: 16        // from the window edge
    readonly property int ctl: 32           // height of a control (compact density)
    readonly property int ctlLarge: 40      // the main button (Start / Stop)
    readonly property int bar: 56           // the header: 7 units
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
    // the edge of what must be found to be used (check box, "i", slider): 3:1 and more
    readonly property color outline: dark ? "#647386" : "#6f7680"
    // the text on a filled colour (rule badges): white or black, whichever reads better
    function onColour(c) {
        var q = Qt.darker(c, 1.0);
        var f = function(v) { return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
        var l = 0.2126 * f(q.r) + 0.7152 * f(q.g) + 0.0722 * f(q.b);
        return 1.05 / (l + 0.05) >= (l + 0.05) / 0.05 ? "#ffffff" : "#000000";
    }
    // text on a filled status colour
    readonly property color onTone: dark ? "#101214" : "#ffffff"
}
