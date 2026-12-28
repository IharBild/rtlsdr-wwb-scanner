import QtQuick 2.0
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12

// My frequencies from a WWB or WSM file: the file holds several lists, the user says which
AppDialog {
    id: root
    Theme { id: colours; dark: root.palette.window.hslLightness < 0.5 }
    title: qsTr("Frequencies from a file")
    modal: true
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(460, parent ? parent.width - 20 : 460)
    footer: ButtonBox {}
    standardButtons: Dialog.Ok | Dialog.Cancel

    property var groups: []
    property var fileSpacing: ({})
    property bool devicesNotSet: false
    property var checks: []
    signal chosen(var groups, var fileSpacing)

    readonly property bool hasSpacing: fileSpacing !== undefined && fileSpacing !== null
                                       && fileSpacing.ch_ch !== undefined

    function kindName(kind) {
        return {devices: qsTr("Channels on the devices"), coordinated: qsTr("Coordinated"),
                backup: qsTr("Backup"), other: qsTr("Other"), wsm: qsTr("WSM project"),
                list: qsTr("List")}[kind] || kind;
    }
    function groupText(group) {
        var name = kindName(group.kind);
        if (group.zone)
            name += ' — ' + group.zone;
        return name + ': ' + group.count;
    }
    function setChecked(index, on) {
        var all = checks.slice();
        all[index] = on;
        checks = all;
    }

    onAboutToShow: {
        var all = [];
        for (var i = 0; i < groups.length; i++)
            all.push(groups[i].checked);
        checks = all;
        useSpacing.checked = true;
    }
    onAccepted: {
        var picked = [];
        for (var i = 0; i < groups.length; i++)
            if (checks[i])
                picked.push(groups[i]);
        root.chosen(picked, hasSpacing && useSpacing.checked ? fileSpacing : ({}));
    }

    ColumnLayout {
        width: root.availableWidth
        ScrollView {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(220, list.implicitHeight)
            clip: true
            ColumnLayout {
                id: list
                Repeater {
                    model: root.groups.length
                    delegate: CheckBox {
                        objectName: 'ownGroup' + index
                        text: root.groups[index] ? root.groupText(root.groups[index]).replace(/</g, '\u2039') : ''
                        checked: !!root.checks[index]
                        onToggled: root.setChecked(index, checked)
                    }
                }
            }
        }
        Label { textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: root.devicesNotSet
            color: colours.warning
            text: qsTr("Several device channels are on one frequency: the devices look not set.")
        }
        CheckBox {
            id: useSpacing
            visible: root.hasSpacing
            checked: true
            text: root.hasSpacing ? qsTr("Take the spacings of this file, kHz: %1").arg(
                [root.fileSpacing.ch_ch, root.fileSpacing.imd_2t3o, root.fileSpacing.imd_2t5o,
                 root.fileSpacing.imd_2t7o, root.fileSpacing.imd_2t9o, root.fileSpacing.imd_3t3o].join(' / ')) : ''
        }
    }
}
