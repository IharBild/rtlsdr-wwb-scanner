// Copyright (c) 2019 Matthew Reid. Changed since 2026-11-04 by IharBild and contributors, see CHANGELOG.md.
// SPDX-License-Identifier: GPL-2.0-only
import QtQuick 2.13
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12

Frame {
    id: root
    Theme { id: edgeTheme; dark: root.palette.window.hslLightness < 0.5 }
    property bool isFloat: true
    property bool showFrame: false
    property bool edged: false      // the field has an edge of its own: on a card of its colour it reads as text (WCAG 1.4.11)
    property bool flat: false       // no room around the label and the field: they stand at the edge of the card
    property real floatPrecision: 3
    property alias name: lbl.text
    property alias labelFontSize: lbl.font.pointSize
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

    // What stands in the field is taken: on Enter, on leaving the field, and when a scan is started
    // while the field is still being edited (audit A-2: F5 scanned the old range). A field nobody
    // typed in changes nothing: the text shows three decimals and the value may have more.
    function commit(){
        if (txtField.text === root.textValue){
            root.resync();
            return;
        }
        // V22.14 (ui-04): a decimal comma (Polish, Russian layouts) was
        // cut off: 470,5 became 470
        var typed = txtField.text.replace(',', '.').trim();
        // "1 518.2" was read as 1 (F-7): a number split by a space is not taken at all
        var v = /\d\s+\d/.test(typed) ? NaN : root.isFloat ? parseFloat(typed) : parseInt(typed);
        if (isNaN(v)){
            v = root.value;         // what can not be read changes nothing: "abc" gave NaN MHz
        } else {
            v = Math.min(root.maximumValue, Math.max(root.minimumValue, v));
        }
        root.value = v;
        // show the value that was taken, and later changes of it
        root.resync();
        root.submit(root.value);
    }

    leftPadding: flat ? 0 : 12
    rightPadding: flat ? 0 : 12
    topPadding: flat ? 0 : 6
    bottomPadding: flat ? 0 : 6

    // fixed-height fields (the top bar): as wide as the digits and the unit need
    implicitWidth: fieldHeight > 0 ? Math.ceil(col.implicitWidth + leftPadding + rightPadding)
                                   : contentWidth + leftPadding + rightPadding

    ColumnLayout {
        id: col
        anchors.fill: parent
        spacing: root.labelGap
        Label { textFormat: Text.PlainText
            id: lbl
            visible: !root.nameInside
            Layout.alignment: Qt.AlignLeft | Qt.AlignBottom
            Layout.fillWidth: root.flat
            elide: root.flat ? Text.ElideRight : Text.ElideNone
            Layout.preferredHeight: root.fieldHeight > 0 ? 16 : -1
            horizontalAlignment: Text.AlignLeft
            verticalAlignment: Text.AlignBottom
        }

        RowLayout {
          Layout.alignment: Qt.AlignLeft | Qt.AlignTop
          Layout.fillWidth: true
          spacing: root.fieldHeight > 0 ? 4 : 8
        TextField {
            id: txtField
            Accessible.name: lbl.text + (root.unit !== '' ? ', ' + root.unit : '')
            Layout.fillWidth: true
            inputMethodHints: Qt.ImhDigitsOnly
            hoverEnabled: true
            ToolTip.visible: root.nameInside && hovered && !activeFocus
            ToolTip.text: lbl.text + (root.unit !== '' ? ', ' + root.unit : '')
            // the name of the field is its placeholder: grey, at the place of the digits,
            // gone as soon as there is something to read there
            placeholderText: root.nameInside && root.showHint ? lbl.text : ''
            maximumLength: 9      // '1766.000' has 8 characters (was cut to '.766.00')
                        implicitWidth: txtMetrics.maxWidth + txtField.leftPadding + txtField.rightPadding
            Layout.minimumWidth: implicitWidth
            implicitHeight: root.fieldHeight > 0 ? root.fieldHeight
                            : txtMetrics.height + txtField.topPadding + txtField.bottomPadding
            text: root.textValue
            // a field of the top bar: the number (and the placeholder) in the middle, with equal room both sides
            horizontalAlignment: root.fieldHeight > 0 ? Text.AlignHCenter : Text.AlignLeft
            onEditingFinished: root.commit()
            Rectangle {
                visible: root.edged
                anchors.fill: parent
                color: 'transparent'
                radius: 3
                border.color: txtField.activeFocus ? edgeTheme.accent : edgeTheme.controlBorder
            }
        }
        // the unit stands right of the field, outside it
        Label { textFormat: Text.PlainText
            visible: root.unit !== '' && root.showHint
            text: root.unit
            opacity: 0.7
            Layout.alignment: Qt.AlignVCenter
        }
        }
    }

    background: Rectangle {
        color: 'transparent'
        border.color: edgeTheme.controlBorder
        border.width: root.showFrame ? 1 : 0
        radius: 3
    }

    FontMetrics {
        id: txtMetrics
        font: txtField.font
        property real maxWidth: txtMetrics.averageCharacterWidth * txtField.maximumLength
    }
}
