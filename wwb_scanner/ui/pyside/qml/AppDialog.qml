import QtQuick 2.12
import QtQuick.Controls 2.12

// V23.6 (expert review UX-8): the one frame of every window of the program: the same dimming of the window behind it,
// the same face and border, closes with Esc. A window that must not block the plot sets modal: false.
Dialog {
    id: root
    Theme { id: frame; dark: root.palette.window.hslLightness < 0.5 }
    modal: true
    dim: true
    closePolicy: Popup.CloseOnEscape
    background: Rectangle {
        color: frame.panel
        border.color: frame.line
        border.width: 1
        radius: 10
    }
    Overlay.modal: Rectangle { color: frame.dark ? "#a6000000" : "#59000000" }
    Overlay.modeless: Rectangle { color: "transparent" }
}
