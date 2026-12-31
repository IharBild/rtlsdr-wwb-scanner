import QtQuick 2.0
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import WwbCompat 1.0

// Bands > My frequencies: drawn on the graph and checked against the threshold.
// 25.12.2026: taken from WWB and WSM files, and checked for intermodulation.
AppDialog {
    id: root
    Theme { id: colours; dark: root.palette.window.hslLightness < 0.5 }
    header: DialogHeader {
        title: root.title
        onDismiss: root.reject()
    }
    property var aids
    property var settings
    title: qsTr("My frequencies")
    modal: true
    anchors.centerIn: Overlay.overlay
    width: Math.min(840, Overlay.overlay ? Overlay.overlay.width - 20 : 840)
    footer: ButtonBox {}
    standardButtons: Dialog.Ok | Dialog.Cancel

    // kHz, 0 = not checked; kept with OK only, like the list
    property var limits: ({})
    property string note: ''
    property string answer: ''
    readonly property var spacingRows: [
        {key: 'ch_ch', name: qsTr("Carriers")},
        {key: 'imd_2t3o', name: '2T3O'},
        {key: 'imd_2t5o', name: '2T5O'},
        {key: 'imd_2t7o', name: '2T7O'},
        {key: 'imd_2t9o', name: '2T9O'},
        {key: 'imd_3t3o', name: '3T3O'}
    ]

    // a new object each time, so that the boxes follow
    function setSpacing(values) {
        var all = {};
        for (var i = 0; i < spacingRows.length; i++) {
            var key = spacingRows[i].key;
            all[key] = values && values[key] !== undefined ? values[key] : 0;
        }
        limits = all;
    }
    function storedSpacing() {
        if (settings.imSpacing !== '') {
            try {
                return JSON.parse(settings.imSpacing);
            } catch (e) {
                console.log('intermodulation spacings not read: ' + e);
            }
        }
        return aids.defaultSpacing();
    }
    function checkNow() {
        answer = aids.intermod(area.text, limits);
    }
    function importFile(address) {
        var got = aids.readShow(address);
        if (got.error !== '') {
            note = got.error;
            return;
        }
        picker.groups = got.groups;
        picker.fileSpacing = got.spacing;
        picker.devicesNotSet = got.devicesNotSet;
        picker.open();
    }
    function addGroups(groups, fileSpacing) {
        var got = aids.addFrequencies(area.text, groups);
        area.text = got.text;
        note = got.message;
        if (fileSpacing && fileSpacing.ch_ch !== undefined)
            setSpacing(fileSpacing);
        answer = '';
    }

    RowLayout {
        width: root.availableWidth
        spacing: 16

        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            Layout.alignment: Qt.AlignTop
            Label { textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: qsTr("One per line: MHz, then a name if you like. Example: 518.200 Vocal 1")
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: 250
                TextArea {
                    id: area
                    background: FieldFrame { field: area }
                    objectName: 'ownText'
                    Accessible.name: qsTr("My frequencies")
                    Keys.onTabPressed: nextItemInFocusChain(true).forceActiveFocus(Qt.TabFocusReason)
                    Keys.onBacktabPressed: nextItemInFocusChain(false).forceActiveFocus(Qt.BacktabFocusReason)
                    selectByMouse: true
                    onTextChanged: root.answer = ''
                }
            }
            Label { textFormat: Text.PlainText
                property string bad: root.aids ? root.aids.badLines(area.text) : ''
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                visible: bad !== ''
                color: colours.warning
                text: qsTr("Not understood: %1").arg(bad)
            }
            Button {
                implicitHeight: 32
                objectName: 'ownImport'
                text: qsTr("From a WWB or WSM file...")
                onClicked: files.open()
            }
            Label { textFormat: Text.PlainText
                objectName: 'ownNote'
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                visible: text !== ''
                text: root.note
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            Layout.alignment: Qt.AlignTop
            Label { textFormat: Text.PlainText
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: qsTr("Intermodulation: least spacing in kHz, 0 = not checked")
            }
            GridLayout {
                columns: 2
                columnSpacing: 12
                Repeater {
                    model: root.spacingRows
                    delegate: RowLayout {
                        id: limit
                        readonly property string key: modelData.key
                        readonly property string name: modelData.name
                        Label { textFormat: Text.PlainText
                            text: limit.name
                            Layout.preferredWidth: 62
                        }
                        IntBox {
                            objectName: 'spacing_' + limit.key
                            from: 0
                            to: 5000
                            stepSize: 25
                            Layout.preferredWidth: 120
                            value: root.limits[limit.key] !== undefined ? root.limits[limit.key] : 0
                            Accessible.name: limit.name
                            onValueModified: {
                                var all = {};
                                for (var k in root.limits)
                                    all[k] = root.limits[k];
                                all[limit.key] = value;
                                root.limits = all;
                                root.answer = '';
                            }
                        }
                    }
                }
            }
            Button {
                implicitHeight: 32
                objectName: 'ownCheck'
                text: qsTr("Check")
                onClicked: root.checkNow()
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: 150
                clip: true
                TextArea {
                    id: result
                    background: FieldFrame { field: result }
                    objectName: 'ownResult'
                    Accessible.name: root.title
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.Wrap
                    text: root.answer
                }
            }
        }
    }

    WwbFileDialog {
        id: files
        title: qsTr("Please choose a file")
        nameFilters: ['WWB / WSM (*.shw *.cws *.wsm *.csv *.txt)', 'All files (*)']
        property var folderSettings: WwbSettings {
            category: 'Folder Preferences'
            property alias showFolder: files.folder
        }
        onAccepted: root.importFile(String(files.fileUrl))
    }

    ImportListDialog {
        id: picker
        objectName: 'ownPicker'
        onChosen: function(groups, fileSpacing) { root.addGroups(groups, fileSpacing) }
    }

    onAboutToShow: {
        area.text = settings.own;
        setSpacing(storedSpacing());
        note = '';
        answer = '';
    }
    onAccepted: {
        settings.own = area.text;
        settings.imSpacing = JSON.stringify(limits);
    }
}
