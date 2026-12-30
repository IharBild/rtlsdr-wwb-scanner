// Copyright (c) 2019-2022 Matthew Reid. Changed since 2026-11-04 by IharBild and contributors, see CHANGELOG.md.
// SPDX-License-Identifier: GPL-2.0-only
import QtQuick 2.0
import GraphUtils 1.0

Item {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root

    property PlotAxis axisX
    property UHFChannels parentChannels

    anchors.top: parent.top
    anchors.bottom: parent.bottom

    property int channel: 14
    property real bandwidth: 6.0
    property real centerFreq: 473.0
    property real lowerFreq: centerFreq - bandwidth / 2
    property real maskedX: 0
    property real maskedWidth: 1
    property real parentWidth: 1
    property color bgColor: Qt.rgba(0,0,0,0)
    property bool darkUi: parentChannels ? parentChannels.darkUi : true
    property color borderColor: darkUi ? '#2e333a' : '#c8c8c8'
    property color textColor: darkUi ? '#7c848e' : '#707070'

    signal updatePosition()

    onAxisXChanged: { Qt.callLater(updatePosition) }
    onParentChannelsChanged: { Qt.callLater(updatePosition) }

    Connections {
        target: root.parentChannels
        function onGeometryUpdate() {
            root.parentWidth = root.parentChannels.width;
            Qt.callLater(updatePosition);
        }
        function onRangeUpdate() { Qt.callLater(updatePosition) }
    }

    onUpdatePosition: {
        if (!parentChannels){
            return;
        }
        var minFreq = parentChannels.min, maxFreq = parentChannels.max,
            axisWidth = parentChannels.width,
            axisHeight = parentChannels.height,
            rightEdge, leftEdge;
        leftEdge = (root.lowerFreq - minFreq) / parentChannels.freqRangeSize * axisWidth;
        root.x = leftEdge
        root.width = root.bandwidth / parentChannels.freqRangeSize * axisWidth;
        rightEdge = leftEdge + root.width;
        if (rightEdge <= 0 || leftEdge >= axisWidth){
            root.visible = false;
            return;
        }
        var leftClip = leftEdge < 0,
            rightClip = rightEdge > axisWidth,
            maskedX, maskedWidth;

        if (leftClip && rightClip){
            maskedX = -leftEdge;
            maskedWidth = axisWidth;
        } else if (leftClip){
            maskedX = -leftEdge;
            maskedWidth = root.width - maskedX;
        } else if (rightClip){
            maskedX = 0;
            maskedWidth = root.width - (rightEdge-axisWidth);
        } else {
            maskedX = 0;
            maskedWidth = root.width;
        }
        root.maskedX = maskedX;
        root.maskedWidth = maskedWidth;
        // zoomed far out the boxes are a few pixels wide: hide them
        root.visible = root.width >= 12;
    }

    Rectangle {
        id: bgRect
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        x: root.maskedX
        width: root.maskedWidth
        color: root.bgColor
        border.color: root.borderColor
        border.width: 1
    }

    Text { textFormat: Text.PlainText
        id: lbl
        // in the part of the channel that is on the screen: zoomed into one channel its number was gone
        anchors.fill: bgRect
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        visible: root.maskedWidth >= lbl.implicitWidth + 6
        text: root.channel.toString()
        color: root.textColor
        font.pointSize: tsz.pt(9)
    }
}
