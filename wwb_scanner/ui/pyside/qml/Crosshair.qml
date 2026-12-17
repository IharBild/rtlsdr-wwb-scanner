import QtQuick 2.0

// The two lines of the cursor. 17.12.2026 (expert review GFX-4): two rectangles instead of a painted item that drew the
// whole plot on the CPU on every mouse move (15.5 ms against 0.9 ms at 200 %).
Item {
    id: root
    enabled: false
    property color bgColor: Qt.rgba(0, 0, 0, 0)
    property color fgColor: Qt.rgba(0, 0, 1, 1)
    property point dataPos: Qt.point(-1, -1)
    property point dataValue: Qt.point(-1, -1)

    signal setData(point pos, point value)
    function requestPaint() {}          // kept for the callers of the old canvas

    onSetData: function(pos, value) {
        root.dataPos = pos;
        root.dataValue = value;
    }

    readonly property bool shown: dataPos.x > 0 && dataPos.y > 0
    Rectangle {
        visible: root.shown
        x: 0; y: Math.round(root.dataPos.y) - 0.5
        width: root.width; height: 1
        color: root.fgColor
    }
    Rectangle {
        visible: root.shown
        x: Math.round(root.dataPos.x) - 0.5; y: 0
        width: 1; height: root.height
        color: root.fgColor
    }
}
