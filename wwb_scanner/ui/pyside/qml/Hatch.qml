import QtQuick 2.12
import GraphUtils 1.0

// diagonal lines: a part of the graph that must not be read as it looks.
// 15.12.2026: not a canvas item any more - it stroked the whole area on the CPU and froze the window for ~35 s
// at the first scan on the owner's PC. HatchPaint repeats one small tile (hatch_item.py).
Item {
    id: root
    property color tone: "#8a919b"
    property real gap: 8
    HatchPaint {
        anchors.fill: parent
        tone: root.tone
        gap: root.gap
    }
}
