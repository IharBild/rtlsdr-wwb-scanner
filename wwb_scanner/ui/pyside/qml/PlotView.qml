import QtQuick 2.12
import QtQuick.Window 2.12
import GraphUtils 1.0

// The plot of the graph: frame colours, grid, axes with their texts and the curves (plot_item.py).
Item {
    id: root

    property PlotAxis axisX
    property PlotAxis axisY
    property string titleX: ''
    property string titleY: ''
    property color backgroundColor: 'black'
    property color plotAreaColor: 'black'
    property color gridColor: '#1f262b'
    property color minorGridColor: '#151b1f'
    property color axisColor: '#303539'
    property color textColor: 'white'
    property font labelFont
    property font titleFont
    property bool darkUi: true

    // room around the plot: the texts of the axes, and below them the scroll line of the graph
    readonly property int labelWidthY: Math.ceil(Math.max(widestY.advanceWidth, narrowestY.advanceWidth))
    readonly property int roomLeft: Math.round(titleMetrics.height + labelWidthY + 26)
    readonly property int roomRight: Math.round(edgeX.advanceWidth / 2 + 16)
    readonly property int roomTop: 22
    readonly property int roomBottom: Math.round(titleMetrics.height + labelMetrics.height + 42)
    readonly property rect plotArea: Qt.rect(roomLeft, roomTop,
                                             Math.max(0, Math.floor(width) - roomLeft - roomRight),
                                             Math.max(0, Math.floor(height) - roomTop - roomBottom))
    property var seriesList: []
    property var activeSeries: null

    function longestLabelY() {
        var all = axisY ? axisY.ticks : [], best = '';
        for (var i = 0; i < all.length; i++)
            if (all[i].text.length > best.length)
                best = all[i].text;
        return best;
    }
    TextMetrics { id: widestY; font: root.labelFont; text: root.longestLabelY() }
    TextMetrics { id: narrowestY; font: root.labelFont; text: '-100' }      // the plot does not move for "-90"
    TextMetrics { id: edgeX; font: root.labelFont; text: '1000' }
    FontMetrics { id: labelMetrics; font: root.labelFont }
    FontMetrics { id: titleMetrics; font: root.titleFont }

    // MHz and dBFS/Hz <-> a place in this item
    function mapToPosition(value) {
        var p = plotArea, sx = axisX.max - axisX.min, sy = axisY.max - axisY.min;
        return Qt.point(p.x + (sx > 0 ? (value.x - axisX.min) / sx * p.width : 0),
                        p.y + (sy > 0 ? (axisY.max - value.y) / sy * p.height : 0));
    }
    function mapToValue(at) {
        var p = plotArea;
        return Qt.point(axisX.min + (p.width > 0 ? (at.x - p.x) / p.width : 0) * (axisX.max - axisX.min),
                        axisY.max - (p.height > 0 ? (at.y - p.y) / p.height : 0) * (axisY.max - axisY.min));
    }

    PlotColours { id: nextColour }
    Component {
        id: seriesComponent
        PlotSeries {
            axisX: root.axisX
            axisY: root.axisY
            plotWidth: root.plotArea.width
            plotHeight: root.plotArea.height
            pixelRatio: root.Screen.devicePixelRatio
        }
    }
    function addSeries() {
        var series = seriesComponent.createObject(root, {'color': nextColour.take(root.darkUi)});
        seriesList = seriesList.concat([series]);
        activeSeries = series;
        return series;
    }
    function removeSeries(series) {
        if (seriesList.indexOf(series) < 0)
            return;
        seriesList = seriesList.filter(function(s) { return s !== series; });
        if (activeSeries === series)
            activeSeries = null;
        series.destroy();
    }

    Rectangle { anchors.fill: parent; color: root.backgroundColor }
    Item {
        id: area
        x: root.plotArea.x; y: root.plotArea.y
        width: root.plotArea.width; height: root.plotArea.height
        Rectangle { anchors.fill: parent; color: root.plotAreaColor }

        // The lines and texts are taken by number: they stay while the axis moves.
        Repeater {
            model: root.axisX ? root.axisX.ticks.length : 0
            Item {
                readonly property var tick: root.axisX.ticks[index] || ({value: 0, minor: true, text: ''})
                readonly property real span: root.axisX.max - root.axisX.min
                x: span > 0 ? Math.round((tick.value - root.axisX.min) / span * area.width) : 0
                height: area.height
                Rectangle { width: 1; height: parent.height; color: parent.tick.minor ? root.minorGridColor : root.gridColor }
                Rectangle { visible: !parent.tick.minor; y: parent.height; width: 1; height: 4; color: root.axisColor }
                Text { textFormat: Text.PlainText
                    objectName: 'tickTextX'
                    x: -width / 2
                    y: parent.height + 5
                    text: parent.tick.text
                    font: root.labelFont
                    color: root.textColor
                }
            }
        }
        Repeater {
            model: root.axisY ? root.axisY.ticks.length : 0
            Item {
                readonly property var tick: root.axisY.ticks[index] || ({value: 0, minor: true, text: ''})
                readonly property real span: root.axisY.max - root.axisY.min
                y: span > 0 ? Math.round((root.axisY.max - tick.value) / span * area.height) : 0
                width: area.width
                Rectangle { height: 1; width: parent.width; color: parent.tick.minor ? root.minorGridColor : root.gridColor }
                Rectangle { visible: !parent.tick.minor; x: -4; height: 1; width: 4; color: root.axisColor }
                Text { textFormat: Text.PlainText
                    objectName: 'tickTextY'
                    x: -width - 6
                    y: -height / 2
                    text: parent.tick.text
                    font: root.labelFont
                    color: root.textColor
                }
            }
        }
        Rectangle { y: area.height; width: area.width; height: 1; color: root.axisColor }
        Rectangle { x: -1; width: 1; height: area.height; color: root.axisColor }

        Item {
            objectName: 'curves'
            anchors.fill: parent
            clip: true
            Repeater {
                model: root.seriesList
                Image {
                    objectName: 'curve'
                    x: modelData ? modelData.imageRect.x : 0
                    y: modelData ? modelData.imageRect.y : 0
                    width: modelData ? modelData.imageRect.width : 0
                    height: modelData ? modelData.imageRect.height : 0
                    source: modelData ? modelData.source : ''
                    opacity: modelData ? modelData.strength : 0
                    cache: false
                    asynchronous: false
                }
            }
        }
    }
    Text { textFormat: Text.PlainText
        x: root.plotArea.x + (root.plotArea.width - width) / 2
        y: root.plotArea.y + root.plotArea.height + 5 + labelMetrics.height + 4
        text: root.titleX
        font: root.titleFont
        color: root.textColor
    }
    Text { textFormat: Text.PlainText
        x: 14 - width / 2 + height / 2
        y: root.plotArea.y + (root.plotArea.height - height) / 2
        rotation: -90
        text: root.titleY
        font: root.titleFont
        color: root.textColor
    }

    // a click on a curve selects its scan
    MouseArea {
        anchors.fill: parent
        onClicked: function(mouse) {
            var best = null, least = 5;
            for (var i = 0; i < root.seriesList.length; i++) {
                var s = root.seriesList[i];
                var d = s.distanceTo(mouse.x - root.plotArea.x, mouse.y - root.plotArea.y);
                if (d >= 0 && d <= least) {         // of two curves the one drawn on top
                    best = s;
                    least = d;
                }
            }
            if (best)
                best.clicked();
        }
    }
}
