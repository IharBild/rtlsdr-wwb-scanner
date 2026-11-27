import QtQuick 2.0

Item {
    id: root
    property real valueMin: 0
    property real valueMax: 1
    property real valueSize: valueMax - valueMin
    property real valueCenter: valueMin + ((valueMax - valueMin) / 2)
    property real scaleFactor: 1
    // V22.14 (uiV-01): zoom in and back gives 0.9999999999999999, and the
    // graph stayed "zoomed" (it no longer followed the data)
    property bool isZoomed: Math.abs(scaleFactor - 1) > 1e-9

    signal valuesChanged(real min, real max)

    function zoom(factor) {
        var cnt = root.valueCenter,
            size = root.valueSize * factor,
            vmin = cnt - size / 2,
            vmax = cnt + size / 2;
        root.valueMin = vmin;
        root.valueMax = vmax;
        var s = root.scaleFactor * factor;
        root.scaleFactor = Math.abs(s - 1) < 1e-9 ? 1 : s;
    }

    function setScale(factor){
        var offsetFactor = factor / root.scaleFactor;
        zoom(offsetFactor);
    }

    function translate(offset){
        var vmin = root.valueMin + offset,
            vmax = root.valueMax + offset;
        root.valueMin = vmin;
        root.valueMax = vmax;
    }

    function translateTo(pos){
        var size = root.valueSize,
            vmin = pos - size/2,
            vmax = pos + size/2;
        root.valueMin = vmin;
        root.valueMax = vmax;
    }

    onValueMinChanged: Qt.callLater(emitValueChange, valueMin, valueMax)
    onValueMaxChanged: Qt.callLater(emitValueChange, valueMin, valueMax)
    onValueSizeChanged: Qt.callLater(emitValueChange, valueMin, valueMax)
    onValueCenterChanged: Qt.callLater(emitValueChange, valueMin, valueMax)

    function emitValueChange(vmin, vmax){
        if (root.valueMin != vmin || root.valueMax != vmax){
            return;
        }
        root.valuesChanged(vmin, vmax);
    }

}
