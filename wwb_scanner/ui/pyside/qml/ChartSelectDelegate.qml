// Copyright (c) 2019 Matthew Reid. Changed since 2026-11-10 by IharBild and contributors, see CHANGELOG.md.
// SPDX-License-Identifier: GPL-2.0-only
import QtQuick 2.12
import QtQuick.Controls 2.12
import GraphUtils 1.0

RadioDelegate {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: control
    property string itemName
    property string age: ''
    property color itemColor: "#8080FF"
    property int itemIndex
    property alias graphVisible: visibleCheckBox.checked
    leftPadding: 4
    rightPadding: 4
    font.pointSize: tsz.pt(9)

    signal colorButtonPressed(int itemIndex)
    signal visibleCheckBoxPressed(int itemIndex, bool state)
    // V20.7
    signal renameRequested(int itemIndex)
    signal deleteRequested(int itemIndex)
    property bool canDelete: true

    onDoubleClicked: control.renameRequested(control.itemIndex)

    objectName: 'scanCard'
    // chosen from the keyboard too: Tab reaches the card, Space selects it
    focusPolicy: Qt.StrongFocus
    property string meta: ''
    property bool live: false
    property real progress: 0
    ToolTip.visible: hovered && (age !== '' || nameLabel.truncated)
    ToolTip.delay: 900
    ToolTip.text: (nameLabel.truncated ? control.itemName + (age !== '' ? '\n' + age : '') : age).replace(/</g, '\u2039')

    // the card of the mockup: accent bar of the selected scan, the box in the curve colour (V23.6, UX-14: no separate dot),
    // the name over the range and the date
    contentItem: Item {
        Column {
            anchors.verticalCenter: parent.verticalCenter
            x: visibleCheckBox.x + visibleCheckBox.width + 8 - control.leftPadding
            width: parent.width - x - (control.live ? liveLabel.width + 8 : menuBtn.width)
            spacing: 1
            Label { textFormat: Text.PlainText
                id: nameLabel
                width: parent.width
                text: control.live ? qsTr("Current scan") + ' \u00b7 ' + Math.round(100 * Math.max(0, Math.min(1, control.progress))) + '%'
                                   : control.itemName
                font.pointSize: control.font.pointSize
                font.bold: true
                color: control.live ? tk.accent : tk.text
                elide: Text.ElideRight
            }
            Label { textFormat: Text.PlainText
                objectName: 'scanCardMeta'
                width: parent.width
                visible: text !== ''
                // the narrow column has no room for "470–600 · 17.12 02:26"; the name above says the range,
                // so the day and the time stay (two scans of one range looked the same)
                readonly property string whenOnly: control.meta.indexOf(' \u00b7 ') > 0
                                                   ? control.meta.split(' \u00b7 ').pop() : control.meta
                TextMetrics { id: wholeMeta; font: metaLabel.font; text: control.meta }
                id: metaLabel
                text: wholeMeta.advanceWidth <= width ? control.meta : whenOnly
                font.pointSize: tsz.pt(9)
                font.family: tk.mono
                color: tk.muted
                elide: Text.ElideRight
            }
        }
    }
    Label { textFormat: Text.PlainText
        id: liveLabel
        objectName: 'scanCardLive'
        visible: control.live
        text: qsTr("REC")
        font.pointSize: tsz.pt(9)
        font.bold: true
        color: tk.accent
        x: control.width - width - 10
        y: (control.height - height) / 2
    }
    BoxCheck {
        id: visibleCheckBox
        objectName: 'scanShowBox'
        Accessible.name: tip + ': ' + control.itemName
        readonly property string tip: qsTr("Show on the graph")
        ToolTip.visible: hovered
        ToolTip.delay: 600
        ToolTip.text: tip
        x: 18
        y: (control.height - height) / 2
        // V23.6 (UX-14): the box has the colour of the curve; filled = shown on the graph
        readonly property color curveColour: control.itemColor
        indicator: Rectangle {
            objectName: 'scanColorBar'
            x: visibleCheckBox.leftPadding
            y: (visibleCheckBox.height - height) / 2
            implicitWidth: 18; implicitHeight: 18
            radius: 4
            color: visibleCheckBox.checked ? visibleCheckBox.curveColour : "transparent"
            border.width: 2
            border.color: visibleCheckBox.curveColour
            Text { textFormat: Text.PlainText
                anchors.centerIn: parent
                visible: visibleCheckBox.checked
                text: '\u2713'
                font.bold: true
                font.pointSize: tsz.pt(9)
                color: tk.dark ? "#10141a" : "#ffffff"
            }
        }
        onToggled: {
            control.visibleCheckBoxPressed(control.itemIndex, visibleCheckBox.checked);
        }
    }
    ToolButton {
        // V20.7: rename / delete
        id: menuBtn
        visible: !control.live
        objectName: 'scanMenuButton'
        text: '\u22ee'
        Accessible.name: qsTr("Colour, rename, delete")
        font.pointSize: tsz.pt(11)
        padding: 0
        width: 24
        height: 26
        x: control.width - width - control.rightPadding
        y: control.topPadding + (control.availableHeight - height) / 2
        onClicked: itemMenu.popup(menuBtn, 0, menuBtn.height)
        ToolTip.visible: hovered
        ToolTip.delay: 600
        ToolTip.text: qsTr("Colour, rename, delete")
    }
    Menu {
        id: itemMenu
        objectName: 'scanItemMenu'
        MenuItem {
            text: qsTr("Colour...")
            onTriggered: control.colorButtonPressed(control.itemIndex)
        }
        MenuItem {
            text: qsTr("Rename...")
            onTriggered: control.renameRequested(control.itemIndex)
        }
        MenuItem {
            text: qsTr("Delete...")
            enabled: control.canDelete
            onTriggered: control.deleteRequested(control.itemIndex)
        }
    }
    // the selected scan: an accent bar at the left edge
    indicator: Rectangle {
        x: 8
        y: 12
        implicitWidth: 4
        height: control.height - 24
        radius: 2
        visible: control.checked
        color: tk.accent
    }

    // the cards of the mockups: 8 px corners; the selected one on the "high" surface with the accent
    // line, the others on the "container" surface with the quiet line
    Theme { id: tk; dark: control.palette.window.hslLightness < 0.5 }
    background: Rectangle {
        implicitWidth: 100
        implicitHeight: 50
        radius: 8
        color: control.checked || control.down ? tk.high
             : control.hovered ? tk.high : tk.raised
        border.width: 1
        border.color: control.checked || control.visualFocus ? tk.accent
                      : control.hovered ? tk.outline : tk.line
    }
}
