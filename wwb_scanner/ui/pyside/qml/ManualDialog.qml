import QtQuick 2.0
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12

// 06.12.2026: the manuals (quick start, how and what we measure) inside the
// program, in the language of the window (View > Language). The text is
// Markdown from wwb_scanner/manual/<language>/; a link to the other page
// switches the page, a web link opens in the browser.
AppDialog {
    id: root
    objectName: 'manualDialog'
    title: qsTr("Manual")
    modal: true
    anchors.centerIn: Overlay.overlay
    width: Math.min(860, Overlay.overlay ? Overlay.overlay.width - 40 : 860)
    height: Math.min(660, Overlay.overlay ? Overlay.overlay.height - 40 : 660)
    header: DialogHeader {
        title: root.title
        onDismiss: root.reject()
    }
    footer: ButtonBox {}
    standardButtons: Dialog.Close

    property var lang          // the Language object of the window
    property string page: 'quick-start'
    // reading lang.code makes the text follow the language at once
    readonly property string body: (lang.code, lang.manual(page))

    // the same text as HTML: the colour of the links is set for the window
    // (the dark flag comes from the window: reading palette.window here crashed Qt when the window
    // theme was switched, 13.12.2026)
    property bool dark: true
    readonly property string rich: (lang.code, lang.manualHtml(page, dark))

    function show(name) {
        page = name;
        open();
    }

    function openLink(link) {
        if (link === 'quick-start.md')
            page = 'quick-start';
        else if (link === 'measurement.md')
            page = 'measurement';
        else if (link.indexOf('https://') === 0)
            Qt.openUrlExternally(link);
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 6

        TabBar {
            id: tabs
            Layout.fillWidth: true
            currentIndex: root.page === 'measurement' ? 1 : 0
            TabButton {
                text: qsTr("Quick start")
                onClicked: root.page = 'quick-start'
            }
            TabButton {
                text: qsTr("How and what we measure")
                onClicked: root.page = 'measurement'
            }
        }

        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth

            Label {
                objectName: 'manualText'
                width: scroll.availableWidth
                text: root.rich
                textFormat: Text.RichText
                wrapMode: Text.Wrap
                onLinkActivated: function(link) { root.openLink(link) }
            }
        }
    }
}
