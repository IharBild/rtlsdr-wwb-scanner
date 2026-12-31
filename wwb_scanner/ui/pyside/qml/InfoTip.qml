import QtQuick 2.12
import QtQuick.Controls 2.12
import GraphUtils 1.0

// V20.7: a small "i" in a circle; hover or click shows what the element
// next to it does
Control {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    property string text
    hoverEnabled: true
    padding: 0
    // from the keyboard: Tab comes to the mark, Space or Enter shows the hint (audit of the windows, D10)
    objectName: 'infoMark'
    activeFocusOnTab: true
    readonly property bool shown: tip.visible
    Accessible.role: Accessible.Button
    Accessible.name: qsTr("Help")
    Accessible.description: root.text
    Keys.onSpacePressed: tip.visible = !tip.visible
    Keys.onReturnPressed: tip.visible = !tip.visible
    Keys.onEnterPressed: tip.visible = !tip.visible
    onActiveFocusChanged: if (!activeFocus) tip.visible = false
    property int tipWidth: 420
    // V23.1 (owner, 03.12.2026): a long hint was one block of text. Every
    // sentence goes on its own line (a sentence ends with . ! or ? and a space
    // before a capital letter: "Off. (default)" and "0.5 dB" do not break);
    // an empty line of the text stays an empty line. The text is escaped:
    // the hint shows the characters it contains, not markup.
    readonly property string html: formatTip(text)

    function formatTip(src){
        var t = String(src === undefined || src === null ? '' : src)
                .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
        var out = '', n = t.length, i, ch, nxt;
        for (i = 0; i < n; i++){
            ch = t.charAt(i);
            if (ch === '\n'){
                out += '<br>';
                continue;
            }
            out += ch;
            if ((ch === '.' || ch === '!' || ch === '?') && i + 2 < n && t.charAt(i + 1) === ' '){
                nxt = t.charAt(i + 2);
                if (nxt !== nxt.toLowerCase() || nxt === '\u00ab'){   // an upper-case letter or «
                    out += '<br>';
                    i++;
                }
            }
        }
        return out;
    }
    Theme { id: colours; dark: root.palette.window.hslLightness < 0.5 }
    implicitWidth: 16
    implicitHeight: 16

    Rectangle {
        id: circle
        anchors.fill: parent
        radius: width / 2
        color: 'transparent'
        border.width: 1
        border.color: area.containsMouse || tip.visible || root.activeFocus ? root.palette.highlight : colours.outline
        Label {
            anchors.centerIn: parent
            text: 'i'
            font.pointSize: tsz.pt(9)
            font.bold: true
            font.italic: true
            color: circle.border.color
        }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        anchors.margins: -4          // 24 x 24 to hit
        hoverEnabled: true
        cursorShape: Qt.WhatsThisCursor
        onClicked: tip.visible = !tip.visible
        onExited: tip.visible = false
        onEntered: tipTimer.restart()
    }
    Timer {
        id: tipTimer
        interval: 350
        onTriggered: if (area.containsMouse) tip.visible = true
    }
    ToolTip {
        id: tip
        objectName: 'infoTip'
        text: root.text
        delay: 0
        timeout: 20000
        // V20.7.2: right above the "i", centred on it; near a window edge the
        // popup is pushed inside (margins)
        parent: root
        margins: 6
        x: Math.round((root.width - width) / 2)
        y: -height - 6
        padding: 10
        contentItem: Label {
            text: root.html
            textFormat: Text.StyledText
            wrapMode: Text.Wrap
            width: Math.min(root.tipWidth, implicitWidth)
            font.pointSize: tsz.pt(9)
            lineHeight: 1.15
        }
        width: Math.min(root.tipWidth + leftPadding + rightPadding, implicitWidth)
    }
}
