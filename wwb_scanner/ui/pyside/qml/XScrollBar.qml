// Copyright (c) 2019 Matthew Reid. Changed since 2026-12-03 by IharBild and contributors, see CHANGELOG.md.
// SPDX-License-Identifier: GPL-2.0-only
import QtQuick 2.0
import QtQuick.Controls 2.12

Item {
    id: root
    property ViewXYScale dataExtents
    property ViewXYScale viewScale
    property real viewSize: .25
    property real viewCenter: 0.5
    property alias bgColor: control.bgColor
    property alias gutterColor: control.gutterColor
    property alias scrolling: control.pressed

    onDataExtentsChanged: {
        handleScaleChanges();
        if (dataExtents){
            dataExtents.valuesChanged.connect(handleScaleChanges);
        }
    }

    onViewScaleChanged: {
        handleScaleChanges();
        if (viewScale){
            viewScale.valuesChanged.connect(handleScaleChanges);
        }
    }

    function handleScaleChanges(){
        Qt.callLater(updateView);
    }

    // V23.1: the handle runs over the positions of the VIEW inside the data
    // (0 = view at the left end, 1 = at the right end); before, it ran over
    // the position of the view centre and half a window stuck out at the ends
    function updateView(){
        var vSize, vCenter;
        if (dataExtents && viewScale){
            var room = dataExtents.valueSize.x - viewScale.valueSize.x;
            vSize = viewScale.valueSize.x / dataExtents.valueSize.x;
            if (room > 1e-9 * dataExtents.valueSize.x){
                vCenter = (viewScale.valueMin.x - dataExtents.valueMin.x) / room;
            } else {
                vCenter = 0.5;
            }
            if (Number.isNaN(vSize) || Number.isNaN(vCenter)){
                return;
            }
            if (vSize < 0){
                return;
            }
            root.viewSize = vSize;
            root.viewCenter = Math.min(Math.max(vCenter, 0), 1);
        }
    }

    function posToViewScale(xPos){
        var vMin = dataExtents.valueMin.x,
            dsize = dataExtents.valueSize.x,
            span = viewScale.valueSize.x,
            room = dsize - span,
            dataCenter;
        if (room > 1e-9 * dsize){
            dataCenter = vMin + span / 2 + Math.min(Math.max(xPos, 0), 1) * room;
        } else {
            dataCenter = vMin + dsize / 2;
        }
        viewScale.translateToX(dataCenter);
    }

    onViewCenterChanged: {
        if (!control.pressed){
            control.setPosition(root.viewCenter);
        }
    }

    Slider {
        id: control
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        orientation: Qt.Horizontal

        // the handle must be found: it was 1.2:1 on the window
        Theme { id: colours; dark: control.palette.window.hslLightness < 0.5 }
        property color bgColor: palette.midlight
        property color gutterColor: colours.outline

        onMoved: {
            root.posToViewScale(control.value);
        }

        function setPosition(pos){
            if (!control.pressed){
                control.value = pos;
            }
        }

        background: Rectangle {
            x: control.leftPadding + 0
            y: control.topPadding + (control.availableHeight - height) / 2
            implicitWidth: 200
            implicitHeight: 8
            width: control.availableWidth
            height: implicitHeight
            radius: 3
            color: control.bgColor
            scale: control.horizontal && control.mirrored ? -1 : 1

            property real gutterWidth: (root.viewSize * width) / 2
            property real position: control.position * width

            Rectangle {
                x: parent.position
                y: 0
                width: x < parent.width - parent.gutterWidth ? parent.gutterWidth : parent.width - x
                height: 8
                radius: 4
                color: control.gutterColor
            }

            Rectangle {
                x: parent.position - width
                y: 0
                width: parent.position > parent.gutterWidth ? parent.gutterWidth : parent.position
                height: 8
                radius: 4
                color: control.gutterColor
            }
        }
    }
}
