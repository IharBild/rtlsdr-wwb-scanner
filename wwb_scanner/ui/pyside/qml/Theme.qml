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
    // window colours: the design system of the Stitch mockups (13.12.2026, stage 4)
    readonly property color bg: dark ? "#0a0f12" : "#ffffff"
    readonly property color panel: dark ? "#0f1418" : "#f5faff"
    readonly property color high: dark ? "#252b2e" : "#e4e9ee"      // surface-container-high: buttons, the selected card
    readonly property color toggleOn: dark ? "#214b61" : "#bde5ff"  // secondary-container: a switch that is on
    readonly property color onToggle: dark ? "#8ed5ff" : "#004965"
    readonly property color raised: dark ? "#1b2024" : "#e4e9ee"
    readonly property color text: dark ? "#dee3e8" : "#171c20"
    readonly property color accent: dark ? "#38bdf8" : "#00668a"
    // macOS has no family "monospace"
    readonly property string mono: Qt.fontFamilies().indexOf('JetBrains Mono') >= 0 ? 'JetBrains Mono'
        : (Qt.platform.os === 'macos' || Qt.platform.os === 'osx') ? 'Menlo' : 'monospace'
    readonly property color error: dark ? "#ff6b6b" : "#b3261e"
    readonly property color warning: dark ? "#f59e0b" : "#8a5a00"
    readonly property color ok: dark ? "#22c55e" : "#17782f"
    readonly property color muted: dark ? "#bdc8d1" : "#3e484f"
    readonly property color card: dark ? "#171c20" : "#eff4f9"
    readonly property color line: dark ? "#3e484f" : "#bdc8d1"
    // the edge of what must be found to be used (check box, "i", slider): 3:1 and more
    readonly property color outline: dark ? "#87929a" : "#6e7980"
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
    readonly property color traceCompareB: dark ? "#a78bfa" : "#6b4bb8"      // violet, dashed
    readonly property color traceSpur: "#8a939b"
    // text on a filled status colour
    readonly property color onTone: dark ? "#0a0f12" : "#ffffff"
}
