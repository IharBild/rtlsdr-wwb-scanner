import QtQuick 2.12

// The colours of the window that have a meaning, one role each, for the dark
// and the light theme. The colours of the country rules stay in bands.py.
QtObject {
    property bool dark: true
    // Sizes of the Stitch mockups (14.12.2026, stage 9: the mockup wins over the 8 px grid):
    // spacing xs 4, sm 8, md 12; a control 26 high, Start 36, the top bar 35, the tool bar 53,
    // the status bar 25. Dialogs keep their own spacing.
    readonly property int half: 4
    readonly property int unit: 8
    readonly property int gap: 4            // between neighbours (buttons, fields)
    readonly property int margin: 12        // from the window edge
    readonly property int ctl: 26           // height of a control (mockup)
    readonly property int ctlLarge: 36      // the main button (Start / Stop)
    readonly property int bar: 53           // the tool bar: 8 + 36 + 8 + the line
    readonly property int topBar: 35        // the top bar with the menu and the receiver
    readonly property int statusBar: 25     // the status bar
    // window colours: the design system of the Stitch mockups (13.12.2026, stage 4)
    readonly property color bg: dark ? "#0a0f12" : "#ffffff"
    readonly property color panel: dark ? "#0f1418" : "#f5faff"
    readonly property color high: dark ? "#252b2e" : "#e4e9ee"      // surface-container-high: buttons, the selected card
    readonly property color toggleOn: dark ? "#214b61" : "#bde5ff"  // secondary-container: a switch that is on
    readonly property color onToggle: dark ? "#8ed5ff" : "#004965"
    readonly property color raised: dark ? "#1b2024" : "#e4e9ee"
    readonly property color text: dark ? "#dee3e8" : "#171c20"
    readonly property color accent: dark ? "#38bdf8" : "#00668a"
    // the keys of a hint as this keyboard has them: Qt puts "Ctrl" of a shortcut on Cmd on a Mac
    property bool mac: Qt.platform.os === 'macos' || Qt.platform.os === 'osx'
    function keys(hint) {
        return mac ? hint.replace(/Ctrl\+(?=\S)/g, '\u2318').replace(/Ctrl /g, '\u2318 ') : hint;
    }
    // macOS has no family "monospace"
    readonly property string mono: Qt.fontFamilies().indexOf('JetBrains Mono') >= 0 ? 'JetBrains Mono'
        : mac ? 'Menlo' : 'monospace'
    readonly property color error: dark ? "#ff6b6b" : "#b3261e"
    readonly property color warning: dark ? "#f59e0b" : "#8a5a00"
    readonly property color ok: dark ? "#22c55e" : "#17782f"
    // the threshold of Bands > Free ranges: not a green (free ranges and own frequencies are green)
    readonly property color threshold: dark ? "#38d6c9" : "#0b6b66"
    // the markers M1..M4 of the graph (V23.6, UX-2): amber, not one of the greens, the teal or the blue of the cursor
    readonly property color marker: dark ? "#ffc247" : "#8f5600"
    readonly property color muted: dark ? "#bdc8d1" : "#3e484f"
    readonly property color card: dark ? "#171c20" : "#eff4f9"
    readonly property color line: dark ? "#3e484f" : "#bdc8d1"
    // the edge of what must be found to be used (check box, "i", slider): 3:1 and more
    readonly property color outline: dark ? "#87929a" : "#6e7980"
    // the edge of a button, a field or a pill (V23.6, UX-9): 3:1 against the surface under it in both themes
    readonly property color controlBorder: dark ? "#87929a" : "#6e7980"
    // the text on a filled colour (rule badges): white or black, whichever reads better
    function onColour(c) {
        var q = Qt.darker(c, 1.0);
        var f = function(v) { return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
        var l = 0.2126 * f(q.r) + 0.7152 * f(q.g) + 0.0722 * f(q.b);
        return 1.05 / (l + 0.05) >= (l + 0.05) / 0.05 ? "#ffffff" : "#000000";
    }
    // the traces and the actions of the design system
    readonly property color cta: "#2563eb"                      // Start
    readonly property color danger: "#dc2626"                   // Stop
    readonly property color traceActive: dark ? "#38bdf8" : "#00668a"
    readonly property color traceCompareA: dark ? "#64748b" : "#64748b"      // slate, solid
    readonly property color traceSpur: "#8a939b"
    // text on a filled status colour
    readonly property color onTone: dark ? "#0a0f12" : "#ffffff"
}
