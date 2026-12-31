import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12

// 30.12.2026: whose program this is and under which licence (GPL v2, sections 1 and 2)
AppDialog {
    id: root
    objectName: 'aboutDialog'
    title: qsTr("About WWB Scanner")
    anchors.centerIn: Overlay.overlay
    width: Math.min(560, Overlay.overlay ? Overlay.overlay.width - 40 : 560)
    header: DialogHeader {
        title: root.title
        onDismiss: root.reject()
    }
    footer: ButtonBox {}
    standardButtons: Dialog.Close

    readonly property string authors: 'Copyright \u00a9 2015\u20132023 Matthew Reid\nCopyright \u00a9 2026 IharBild'
    readonly property string sourcePage: 'https://github.com/IharBild/rtlsdr-wwb-scanner'
    readonly property string originalPage: 'https://github.com/nocarryr/rtlsdr-wwb-scanner'
    property string openedLink: ''          // the last link that was clicked (tests)

    function openLink(link) {
        openedLink = link;
        Qt.openUrlExternally(link);
    }

    component Line: Label {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
    }
    component Link: Label {
        property string address
        Layout.fillWidth: true
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: address
        font.underline: true
        color: root.palette.link
        activeFocusOnTab: true
        Accessible.role: Accessible.Link
        Accessible.name: address
        Keys.onReturnPressed: root.openLink(address)
        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: root.openLink(parent.address)
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 10

        Line {
            objectName: 'aboutVersion'
            text: Qt.application.name + ' ' + Qt.application.version
            font.bold: true
        }
        Line {
            objectName: 'aboutAuthors'
            text: root.authors
        }
        Line { text: qsTr("This is a changed version of the program by Matthew Reid. Changed since November 2026.") }
        Line {
            objectName: 'aboutLicence'
            text: qsTr("Free software under the GNU General Public License, version 2: you may use, copy, change and sell it under the terms of that license. There is no warranty.")
        }
        Line { text: qsTr("Source code and the text of the license:") }
        Link { objectName: 'aboutSource'; address: root.sourcePage }
        Line { text: qsTr("The original program:") }
        Link { objectName: 'aboutOriginal'; address: root.originalPage }
        Line { text: qsTr("The licenses of Qt, Python and the other parts are in the folder licenses of the ready-made program.") }
        Line { text: qsTr("Shure, Wireless Workbench and Sennheiser are trademarks of their owners. This program does not come from them.") }
    }
}
