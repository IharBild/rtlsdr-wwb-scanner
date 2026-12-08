import QtQuick 2.12

// View > Layout grid: lines of the 8 px grid over the whole window, a stronger
// one every 64 px, so the place of every element can be checked by eye. Off by
// default; it does not take the mouse.
Item {
    id: root
    property int step: 8
    property int major: 64
    property color lineColor: "#ff3d9a"
    enabled: false
    visible: false
    Repeater {
        model: root.visible ? Math.ceil(root.width / root.step) : 0
        Rectangle {
            x: index * root.step
            width: 1
            height: root.height
            color: root.lineColor
            opacity: index % (root.major / root.step) === 0 ? 0.45 : 0.14
        }
    }
    Repeater {
        model: root.visible ? Math.ceil(root.height / root.step) : 0
        Rectangle {
            y: index * root.step
            height: 1
            width: root.width
            color: root.lineColor
            opacity: index % (root.major / root.step) === 0 ? 0.45 : 0.14
        }
    }
}
