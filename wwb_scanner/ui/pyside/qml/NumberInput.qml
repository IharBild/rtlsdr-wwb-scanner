import QtQuick 2.13
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12

Frame {
    id: root
    property bool isFloat: true
    property bool showFrame: false
    property real floatPrecision: 3
    property alias name: lbl.text
    property alias labelFontSize: lbl.font.pointSize
    property alias inputFontSize: txtField.font.pointSize
    // the height of the field and the gap to its label; 0 = as the font needs it
    property int fieldHeight: 0
    property int labelGap: 1
    // shown at the right end of the field, so a number is never read in the wrong unit
    property string unit: ''
    // the name goes into the field as a grey hint (with the unit) and is hidden while the
    // field is being edited; the label above the field is not drawn then
    property bool nameInside: false
    property bool showHint: true        // a narrow window drops the hint and the unit; a tooltip names the field
    property real value: 0
    // V22.14 (AUD23-04): limits of what can be typed; a field without them
    // keeps whatever was typed (the scan says why it can not start)
    property real minimumValue: -Infinity
    property real maximumValue: Infinity
    property string textValue: isFloat ? value.toFixed(root.floatPrecision): parseInt(value).toString()
    signal submit(real value)

    // V22.14 (UI-02): a value set by the program (a preset, Cancel, the dialog
    // opened again) replaces a text typed and not finished
    function resync(){
        txtField.text = Qt.binding(function(){ return root.textValue; });
    }
    onValueChanged: resync()
    onVisibleChanged: if (visible) resync()

    leftPadding: 12
    rightPadding: 12
    topPadding: 6
    bottomPadding: 6

    // fixed-height fields (the top bar): the width is a multiple of 8, the label included
    implicitWidth: fieldHeight > 0 ? Math.ceil((col.implicitWidth + leftPadding + rightPadding) / 8) * 8
                                   : contentWidth + leftPadding + rightPadding

    ColumnLayout {
        id: col
        anchors.fill: parent
        spacing: root.labelGap
        Label {
            id: lbl
            visible: !root.nameInside
            Layout.alignment: Qt.AlignLeft | Qt.AlignBottom
            Layout.preferredHeight: root.fieldHeight > 0 ? 16 : -1
            horizontalAlignment: Text.AlignLeft
            verticalAlignment: Text.AlignBottom
        }

        RowLayout {
          Layout.alignment: Qt.AlignLeft | Qt.AlignTop
          Layout.fillWidth: true
          spacing: 8
        TextField {
            id: txtField
            Layout.fillWidth: true
            inputMethodHints: Qt.ImhDigitsOnly
            hoverEnabled: true
            ToolTip.visible: root.nameInside && hovered && !activeFocus
            ToolTip.text: lbl.text + (root.unit !== '' ? ', ' + root.unit : '')
            Binding { target: txtField; property: 'rightPadding'; value: nameHint.implicitWidth + 12; when: root.nameInside && root.showHint }
            Label {
                id: nameHint
                visible: root.nameInside && root.showHint && !txtField.activeFocus
                text: lbl.text
                font.pointSize: 9
                opacity: 0.5
                anchors.right: parent.right
                anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
            }
            maximumLength: 9      // '1766.000' has 8 characters (was cut to '.766.00')
            // on the grid (a multiple of 8) where the field has a fixed height
            implicitWidth: root.fieldHeight > 0
                           ? Math.ceil((txtMetrics.maxWidth + txtField.leftPadding + txtField.rightPadding) / 8) * 8
                           : txtMetrics.maxWidth + txtField.leftPadding + txtField.rightPadding
            Layout.minimumWidth: implicitWidth
            implicitHeight: root.fieldHeight > 0 ? root.fieldHeight
                            : txtMetrics.height + txtField.topPadding + txtField.bottomPadding
            text: root.textValue
            horizontalAlignment: Text.AlignLeft
            onEditingFinished: {
                // V22.14 (ui-04): a decimal comma (Polish, Russian layouts) was
                // cut off: 470,5 became 470
                var typed = txtField.text.replace(',', '.');
                var v = root.isFloat ? parseFloat(typed) : parseInt(typed);
                var limited = isFinite(root.minimumValue) || isFinite(root.maximumValue);
                if (isNaN(v) && limited){
                    v = root.value;
                } else if (!isNaN(v)) {
                    v = Math.min(root.maximumValue, Math.max(root.minimumValue, v));
                }
                root.value = v;
                // show the value that was taken, and later changes of it
                root.resync();
                root.submit(root.value);
            }
        }
        // the unit stands right of the field, outside it
        Label {
            visible: root.unit !== '' && root.showHint
            text: root.unit
            opacity: 0.7
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 32           // fixed: the field itself stays a multiple of 8
        }
        }
    }

    background: Rectangle {
        color: 'transparent'
        border.color: root.palette.mid
        border.width: root.showFrame ? 1 : 0
        radius: 3
    }

    FontMetrics {
        id: txtMetrics
        font: txtField.font
        property real maxWidth: txtMetrics.averageCharacterWidth * txtField.maximumLength
    }
    FontMetrics {
        id: lblMetrics
        font: lbl.font
    }
}
