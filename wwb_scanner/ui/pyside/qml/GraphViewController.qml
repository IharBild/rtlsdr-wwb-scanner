// Copyright (c) 2019 Matthew Reid. Changed since 2026-11-15 by IharBild and contributors, see CHANGELOG.md.
// SPDX-License-Identifier: GPL-2.0-only
import QtQuick 2.0

Item {
    id: root

    property var axisX
    property var axisY

    property ViewXYScale dataExtents: dataExtents
    property ViewXYScale viewScale: viewScale
    property alias dataMin: dataExtents.valueMin
    property alias dataMax: dataExtents.valueMax
    property point origDataMin: Qt.point(0, 1)
    property point origDataMax: Qt.point(0, 1)
    property alias viewMin: viewScale.valueMin
    property alias viewMax: viewScale.valueMax
    property alias viewCenter: viewScale.valueCenter
    property real defaultZoomIncr: 0.125
    property real scrollIncrFactor: 0.125
    property point scrollIncr: Qt.point(1, 1)
    property alias isZoomed: viewScale.isZoomed
    property bool isScrolled: false
    property bool isDefault: root.isZoomed || root.isScrolled ? false : true

    // 16.12.2026 (py-spy of the freeze at a scan): the new extents changed min and max of
    // both axes one by one, and twice over (min and max arrived separately), and each change made Qt Charts rebuild the
    // outline of every curve (26 % of the GUI thread). Min and max now arrive together,
    // a value is set only when it differs (a scan mostly moves the top of the level axis).
    property bool batching: false

    function setDataExtents(vmin, vmax){
        root.origDataMin = vmin;
        root.origDataMax = vmax;
        root.batching = true;
        dataExtents.setValueExtents(vmin, vmax);
        root.batching = false;
        if (root.isDefault){
            viewScale.setValueMin(root.dataMin);
            viewScale.setValueMax(root.dataMax);
            updateAxes();
        } else {
            root.followData();
        }
    }

    // 22.12.2026 (audit A-3): zoomed or scrolled, the view did not follow the data at all: a stronger peak
    // left the level axis and a scan of another range stayed out of sight. The levels are never zoomed by
    // the user and follow the data; the frequencies in view stay, moved inside the data; a view that would
    // be as wide as the data or wider shows the whole of it.
    function followData(){
        if (!viewScale.isZoomed || viewScale.valueSize.x >= dataExtents.valueSize.x * (1 - 1e-9)){
            root.showAll();
            return;
        }
        viewScale.setYExtents(root.dataMin.y, root.dataMax.y);
        keepInData();
        updateAxes();
    }

    // 22.12.2026 (PC check): the data extents hold the other scans too, so followData() kept the frequencies
    // in view and a new scan of another range was added out of sight. A scan wholly outside the view: the view
    // goes to it. One that is in view, even in part, leaves the view where it is.
    function reveal(lo, hi){
        var span = viewScale.valueSize.x,
            dsize = dataExtents.valueSize.x;
        if (root.isDefault || !(span > 0) || (lo < viewScale.valueMax.x && hi > viewScale.valueMin.x)){
            return;
        }
        if (hi - lo >= dsize * (1 - 1e-9)){
            root.showAll();
            return;
        }
        viewScale.zoomX((hi - lo) / span);
        viewScale.translateToX((lo + hi) / 2);
        keepInData();
        root.isScrolled = true;
        updateAxes();
    }

    function showAll(){
        viewScale.setScale(1, 1);
        viewScale.setValueMin(root.dataMin);
        viewScale.setValueMax(root.dataMax);
        root.isScrolled = false;
        updateAxes();
    }

    onAxisXChanged: {
        if (!root.axisX){
            return;
        }
        if (root.dataMin.x == 0 && root.dataMax.x == 1){
            dataExtents.setXExtents(root.axisX.min, root.axisX.max);
        }
    }

    onAxisYChanged: {
        if (!root.axisY){
            return;
        }
        if (root.dataMin.y == 0 && root.dataMax.y == 1){
            dataExtents.setYExtents(root.axisY.min, root.axisY.max);
        }
    }

    onDataMinChanged: {
        if (root.isDefault && !root.batching){
            viewScale.setValueMin(root.dataMin);
            updateAxes();
        }
    }

    onDataMaxChanged: {
        if (root.isDefault && !root.batching){
            viewScale.setValueMax(root.dataMax);
            updateAxes();
        }
    }

    function updateScrollIncr(){
        var size = viewScale.valueSize;
        root.scrollIncr.x = size.x * root.scrollIncrFactor;
        root.scrollIncr.y = size.y * root.scrollIncrFactor;
    }

    // A change below this part of the span (0.5 %: a few pixels of the plot, and the headroom above and below
    // the data is larger) leaves the axis where it is. With a scan running the ends of the level axis moved by
    // hundredths of a dB with every tile and each such change rebuilt every curve (py-spy, 16.12.2026).
    // The comparison is with the axis itself, so nothing adds up: the axis never lags by more than this.
    readonly property real axisTolerance: 1 / 200

    // Set by Graph.qml: the Python helper that moves both ends of an axis in one change.
    property var rangeSetter: null

    // 22.12.2026 (audit A-4): the tolerance may leave a frequency axis wider than the view, never narrower
    // (``whole``): the end of a scan a little wider than the one before was cut off, and Reset did not help.
    function axisPair(axis, lo, hi, span, whole){
        var cuts = !!whole && (axis.min - lo > 1e-9 || hi - axis.max > 1e-9),
            moveLo = cuts || Math.abs(axis.min - lo) > span * root.axisTolerance,
            moveHi = cuts || Math.abs(axis.max - hi) > span * root.axisTolerance;
        if (moveLo && moveHi && root.rangeSetter && root.rangeSetter.setAxisRange(axis, lo, hi)){
            return;
        }
        if (moveLo){
            axis.min = lo;
        }
        if (moveHi){
            axis.max = hi;
        }
    }

    function updateAxes(){
        if (root.axisX && root.axisY){
            var sx = Math.abs(root.viewMax.x - root.viewMin.x),
                sy = Math.abs(root.viewMax.y - root.viewMin.y);
            root.axisPair(root.axisX, root.viewMin.x, root.viewMax.x, sx, true);
            root.axisPair(root.axisY, root.viewMin.y, root.viewMax.y, sy);
        }
    }

    // V23.1 (owner, 03.12.2026): the view never leaves the scanned range - no
    // negative frequencies, nothing above the last point. Zoom out stops at
    // the whole range; the view is moved back inside after each zoom.
    function keepInData(){
        var span = viewScale.valueSize.x,
            dsize = dataExtents.valueSize.x;
        if (!(span > 0) || !(dsize > 0)){
            return;
        }
        if (span >= dsize * (1 - 1e-9)){
            viewScale.translateToX(dataExtents.valueCenter.x);
            return;
        }
        var cur = viewScale.valueCenter.x,
            lo = dataExtents.valueMin.x + span / 2,
            hi = dataExtents.valueMax.x - span / 2,
            pos = Math.min(Math.max(cur, lo), hi);
        if (pos !== cur){
            viewScale.translateToX(pos);
        }
    }

    // the narrowest view: two points of a scan of 25 kHz
    readonly property real minSpanMHz: 0.05
    function zoomXBy(factor){
        var span = viewScale.valueSize.x,
            dsize = dataExtents.valueSize.x;
        if (span > 0 && dsize > 0 && factor > 1){
            factor = Math.min(factor, dsize / span);
        }
        if (span > 0 && factor < 1){
            factor = Math.max(factor, Math.min(1, root.minSpanMHz / span));
        }
        viewScale.zoomX(factor);
        keepInData();
    }

    // mouse wheel: the frequency under the cursor stays under it
    function zoomXAt(factor, value){
        var span = viewScale.valueSize.x,
            center = viewScale.valueCenter.x,
            dsize = dataExtents.valueSize.x;
        if (!(span > 0) || !(dsize > 0)){
            return;
        }
        if (factor > 1){
            factor = Math.min(factor, dsize / span);
        }
        if (factor < 1){
            factor = Math.max(factor, Math.min(1, root.minSpanMHz / span));
        }
        viewScale.zoomX(factor);
        viewScale.translateToX(value - (value - center) * factor);
        keepInData();
        root.isScrolled = span * factor < dsize * (1 - 1e-9);
    }

    // a span of a remark: three times its width, at least 4 MHz around it
    function showRange(lo, hi){
        var span = viewScale.valueSize.x,
            dsize = dataExtents.valueSize.x;
        if (!(span > 0) || !(dsize > 0)){
            return;
        }
        var want = Math.min(Math.max((hi - lo) * 3, 4), dsize);
        viewScale.zoomX(want / span);
        viewScale.translateToX((lo + hi) / 2);
        keepInData();
        root.isScrolled = true;
    }

    // dragging the graph: by ``delta`` MHz, never past the data
    function panBy(delta){
        viewScale.translateToX(viewScale.valueCenter.x + delta);
        keepInData();
        if (viewScale.valueSize.x < dataExtents.valueSize.x * (1 - 1e-9))
            root.isScrolled = true;
    }

    function scrollLeft(){
        var curPos = root.viewCenter.x,
            newPos = curPos - root.scrollIncr.x;
        viewScale.translateToX(newPos);
        keepInData();               // V23.1: stops at the end, not a step short of it
        root.isScrolled = true;
    }

    function scrollRight(){
        var curPos = root.viewCenter.x,
            newPos = curPos + root.scrollIncr.x;
        viewScale.translateToX(newPos);
        keepInData();
        root.isScrolled = true;
    }

    function reset(){
        dataExtents.setValueExtents(root.origDataMin, root.origDataMax);
        root.showAll();         // the size of the data of now, not the one zoomed from
    }

    ViewXYScale {
        id: dataExtents
        onValuesChanged: function(min, max) {
            if (root.isDefault){
                viewScale.setValueExtents(min, max);
            }
        }
    }

    ViewXYScale {
        id: viewScale
        onValuesChanged: function(min, max) {
            root.updateAxes();
        }
        onValueSizeChanged: {
            root.updateScrollIncr();
        }
    }
}
