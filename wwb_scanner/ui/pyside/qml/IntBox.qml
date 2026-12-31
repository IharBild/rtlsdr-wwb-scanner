import QtQuick 2.15
import QtQuick.Controls 2.12

// A box for a whole number that takes what is typed as it is written (deep test 27.12.2026, W-6): with the
// locale's own reading "3,5" became 35 and "87.5" became 875. A comma or a point is the decimal mark, the
// number is rounded, and it is shown without separators of thousands (they would be read back as decimals).
SpinBox {
    id: root
    editable: true
    background: FieldFrame { field: root }
    // the focus is in the text of the box: a screen reader reads the name from there
    Component.onCompleted: if (contentItem) contentItem.Accessible.name = Qt.binding(function() { return root.Accessible.name })
    property bool negativeOnly: false       // a level in dBFS: "95" is -95 (W-5)
    validator: RegularExpressionValidator { regularExpression: /\s*[-+]?\d{0,6}([.,]\d{0,3})?\s*/ }
    textFromValue: function(value) { return String(value); }
    valueFromText: function(text) {
        var t = String(text).trim().replace(',', '.');
        var v = Number(t);
        if (t === '' || !isFinite(v))
            return root.value;
        if (root.negativeOnly && v > 0)
            v = -v;
        return Math.round(v);
    }
}
