import QtQuick 2.12

// diagonal lines: a part of the graph that must not be read as it looks
Canvas {
    property color tone: "#8a919b"
    property real gap: 8
    onToneChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
        var ctx = getContext('2d');
        ctx.reset();
        ctx.strokeStyle = tone;
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (var x = -height; x < width; x += gap) {
            ctx.moveTo(x, height);
            ctx.lineTo(x + height, 0);
        }
        ctx.stroke();
    }
}
