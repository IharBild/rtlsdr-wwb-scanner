import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import GraphUtils 1.0

// V18 "Bands": choose your systems (Shure, Sennheiser) and the country;
// the next scan covers only the bands of these systems, and every band is
// marked with what the country allows there.
AppDialog {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    title: qsTr("Bands: your systems and the country")
    modal: true
    anchors.centerIn: Overlay.overlay
    width: Math.min(940, Overlay.overlay ? Overlay.overlay.width - 40 : 940)
    height: Math.min(660, Overlay.overlay ? Overlay.overlay.height - 40 : 660)
    padding: 10
    header: DialogHeader {
        title: root.title
        onDismiss: root.reject()
    }

    property var bands
    property var config
    property var settings
    property var countries: []
    property var legendRows: []
    property var chosen: ({})
    property var info: ({})
    // Max hold: the plan is read this many times in a row
    property int passes: 1
    property string filterText: ''
    readonly property int rowCount: sysModel.count
    // the system whose bands the middle list shows
    property string family: ''
    readonly property var families: familyModel
    readonly property var shownBands: shownModel
    readonly property var pickedBands: chosenModel
    readonly property bool narrow: width < 900

    function chosenIds() {
        var out = [];
        for (var k in chosen)
            if (chosen[k]) out.push(k);
        return out;
    }
    function load() {
        countries = bands.countries();
        legendRows = bands.legend();
        var idx = -1, factory = 0;
        for (var i = 0; i < countries.length; i++) {
            if (countries[i].code == settings.country) idx = i;
            if (countries[i].code == 'PL') factory = i;
        }
        if (idx < 0 && countries.length) {
            // V22.14 (w3b-004): without a stored country the list showed one
            // country and every band was computed for none ("No data")
            idx = factory;
            settings.country = countries[idx].code;
        }
        countryCombo.currentIndex = idx;
        var c = {};
        try {
            var ids = JSON.parse(settings.selected);
            for (var j = 0; j < ids.length; j++) c[ids[j]] = true;
        } catch (e) { }
        chosen = c;
        family = '';
        fill();
    }
    function fill() {
        var rows = bands.systems(settings.country), f = filterText.toLowerCase();
        sysModel.clear();
        for (var i = 0; i < rows.length; i++) {
            var r = rows[i];
            var hay = (r.section + ' ' + r.band + ' ' + r.ranges).toLowerCase();
            if (f && hay.indexOf(f) < 0 && !chosen[r.id]) continue;
            r.on = chosen[r.id] ? true : false;
            sysModel.append(r);
        }
        fillFamilies();
        refresh();
    }
    // left list: every system with the number of its chosen bands; the one
    // shown stays, else the first with a chosen band, else the first
    function fillFamilies() {
        var names = [], counts = {};
        var rows = bands.systems(settings.country);
        for (var i = 0; i < rows.length; i++) {
            var name = rows[i].section;
            if (counts[name] === undefined) {
                counts[name] = 0;
                names.push(name);
            }
            if (chosen[rows[i].id])
                counts[name]++;
        }
        familyModel.clear();
        var first = '';
        for (var j = 0; j < names.length; j++) {
            familyModel.append({'name': names[j], 'chosen': counts[names[j]]});
            if (!first && counts[names[j]] > 0)
                first = names[j];
        }
        if (names.indexOf(family) < 0)
            family = first || (names.length ? names[0] : '');
        fillShown();
    }
    // with a filter the middle list holds the matches of all systems
    function fillShown() {
        shownModel.clear();
        chosenModel.clear();
        var f = filterText.toLowerCase();
        for (var i = 0; i < sysModel.count; i++) {
            var r = sysModel.get(i);
            var matches = (r.section + ' ' + r.band + ' ' + r.ranges).toLowerCase().indexOf(f) >= 0;
            if (f ? matches : r.section === family)
                shownModel.append(copyRow(r));
        }
        var rows = bands.systems(settings.country);
        for (var j = 0; j < rows.length; j++)
            if (chosen[rows[j].id])
                chosenModel.append(copyRow(rows[j]));
    }
    function copyRow(r) {
        return {'id': r.id, 'section': r.section, 'band': r.band, 'ranges': r.ranges,
                'label': r.label, 'color': String(r.color), 'detail': r.detail, 'status': r.status,
                'on': chosen[r.id] ? true : false};
    }
    function showFamily(name) {
        family = name;
        filterField.text = '';
        fillShown();
    }
    function refresh() {
        info = bands.summary(settings.country, JSON.stringify(chosenIds()));
    }
    function setChosen(id, on) {
        var c = chosen;
        c[id] = on;
        chosen = c;
        for (var i = 0; i < sysModel.count; i++)
            if (sysModel.get(i).id == id) sysModel.setProperty(i, 'on', on);
        settings.selected = JSON.stringify(chosenIds());
        // after the click is handled: the row that was clicked may go away
        fillFamilies();
        refresh();
    }
    function timeText(s) {
        s = Math.round(s || 0);
        return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2);
    }

    onOpened: load()

    ListModel { id: sysModel }
    ListModel { id: familyModel }
    ListModel { id: shownModel }
    ListModel { id: chosenModel }
    Theme { id: colours; dark: root.palette.window.hslLightness < 0.5 }
    RuleText { id: ruleNames }

    contentItem: ColumnLayout {
        spacing: 6

        RowLayout {
            Layout.fillWidth: true
            Label { textFormat: Text.PlainText; text: qsTr("Country:") }
            ComboBox {
                id: countryCombo
                Layout.preferredWidth: 230
                model: root.countries
                textRole: 'text'
                onActivated: function(index) {
                    root.settings.country = root.countries[index].code;
                    root.fill();
                }
            }
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 26
                radius: 6
                color: colours.bg
                border.color: colours.line
                visible: regulatorText.text.length > 0
            Label { textFormat: Text.PlainText
                id: regulatorText
                anchors.fill: parent
                anchors.leftMargin: 8
                anchors.rightMargin: 8
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
                font.pointSize: tsz.pt(9)
                font.family: colours.mono
                ToolTip.visible: truncated && regulatorMouse.containsMouse
                ToolTip.text: text
                MouseArea { id: regulatorMouse; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                text: (root.info.regulator ? qsTr("Regulator: %1.").arg(root.info.regulator) + '  ' : '')
                      + qsTr("Source: %1").arg(root.info.source || '')
                      + (root.info.note ? '.  ' + root.info.note : '')
            }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            TextField {
                id: filterField
                background: FieldFrame { field: filterField }
                Layout.preferredWidth: 260
                placeholderText: qsTr("Filter: QLX, PSM 1000, G51, ew 300...")
                selectByMouse: true
                onTextChanged: { root.filterText = text; root.fill(); }
            }
            Item { Layout.fillWidth: true }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10

            ColumnLayout {
                Layout.preferredWidth: root.narrow ? 190 : 200
                Layout.maximumWidth: root.narrow ? 190 : 200
                Layout.fillHeight: true
                spacing: 4
            Label { textFormat: Text.PlainText
                Layout.fillWidth: true
                text: qsTr("Manufacturer and model")
                font.pointSize: tsz.pt(9)
                font.bold: true
                color: colours.muted
                elide: Text.ElideRight
            }
            Frame {
                Layout.fillWidth: true
                Layout.fillHeight: true
                padding: 2
                ListView {
                    id: familyList
                    objectName: 'bandsFamilies'
                    anchors.fill: parent
                    clip: true
                    model: familyModel
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { }
                    delegate: ItemDelegate {
                        width: familyList.width - 12
                        height: 30
                        highlighted: !root.filterText && model.name === root.family
                        onClicked: root.showFamily(model.name)
                        contentItem: RowLayout {
                            spacing: 4
                            Label { textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: model.name || ''
                                elide: Text.ElideRight
                                font.bold: model.chosen > 0
                                // on the accent colour; in the light theme it was black on dark blue
                                color: !root.filterText && model.name === root.family
                                       ? root.palette.highlightedText : colours.text
                            }
                            Label { textFormat: Text.PlainText
                                visible: model.chosen > 0
                                text: model.chosen || ''
                                color: !root.filterText && model.name === root.family
                                       ? root.palette.highlightedText : colours.ok
                                font.bold: true
                            }
                        }
                    }
                }
            }

            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 4
            RowLayout {
                Layout.fillWidth: true
                Label { textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: root.filterText ? '' : root.family
                    font.pointSize: tsz.pt(9)
                    font.bold: true
                    elide: Text.ElideRight
                }
                Label { textFormat: Text.PlainText
                    objectName: 'bandsCount'
                    text: qsTr("bands: %1").arg(shownModel.count)
                    font.pointSize: tsz.pt(9)
                    font.family: colours.mono
                    color: colours.muted
                }
            }
            Frame {
                Layout.fillWidth: true
                Layout.fillHeight: true
                padding: 2
                ListView {
                    id: sysList
                    objectName: 'bandsList'
                    anchors.fill: parent
                    clip: true
                    model: shownModel
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { }
                    // the system is named above the list; a filter shows several
                    section.property: root.filterText ? 'section' : ''
                    section.delegate: Label { textFormat: Text.PlainText
                        text: section
                        font.bold: true
                        topPadding: 6
                        leftPadding: 4
                        bottomPadding: 2
                    }
                    delegate: ItemDelegate {
                        id: sysRow
                        width: sysList.width - 12
                        height: 36
                        padding: 0
                        onClicked: Qt.callLater(root.setChosen, model.id, !model.on)
                        // V22.15: while the list is rebuilt a row has no data for a moment
                        // under the row: above it the tip covered the first row of the list
                        ToolTip {
                            y: sysRow.height + 2
                            visible: sysRow.hovered && !!model.detail
                            delay: 400
                            text: model.detail || ''
                        }
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 6
                            spacing: 6
                            BoxCheck {
                                checked: model.on
                                Accessible.name: (model.band || '') + ' ' + (model.ranges || '')
                                onClicked: Qt.callLater(root.setChosen, model.id, checked)
                            }
                            Label { textFormat: Text.PlainText
                                text: model.band || ''
                                Layout.preferredWidth: root.narrow ? 54 : 70
                                elide: Text.ElideRight
                                font.bold: model.on
                            }
                            Label { textFormat: Text.PlainText
                                // the frequencies are the point of the row: the unit
                                // goes first when the window is narrow
                                text: (model.ranges || '') + (root.narrow ? '' : ' ' + qsTr("MHz"))
                                font.family: colours.mono
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                            }
                            Rectangle {
                                implicitWidth: badge.implicitWidth + 10
                                Layout.minimumWidth: root.narrow ? 0 : 80
                                Layout.preferredHeight: 18
                                radius: 3
                                color: model.color || 'transparent'
                                Label { textFormat: Text.PlainText
                                    id: badge
                                    anchors.centerIn: parent
                                    text: model.status ? ruleNames.icon(model.status) + ' ' + ruleNames.of(model.status, model.label)
                                                       : model.label || ''
                                    color: colours.onColour(model.color || '#6f7680')
                                    font.pointSize: tsz.pt(9)
                                }
                            }
                        }
                    }
                }
            }
            }

            ColumnLayout {
                Layout.preferredWidth: root.narrow ? 200 : 270
                Layout.maximumWidth: root.narrow ? 200 : 270
                Layout.fillHeight: true
                RowLayout {
                    Layout.fillWidth: true
                    Label { textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: qsTr("%1 band(s) chosen").arg(chosenModel.count)
                        wrapMode: Text.Wrap
                        font.bold: true
                    }
                    ToolButton {
                        text: qsTr("Clear")
                        enabled: chosenModel.count > 0
                        onClicked: {
                            root.chosen = ({});
                            root.settings.selected = '[]';
                            root.fill();
                        }
                    }
                }
                ListView {
                    id: chosenList
                    objectName: 'bandsChosen'
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(contentHeight, 210)
                    clip: true
                    spacing: 6
                    model: chosenModel
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { }
                    delegate: Rectangle {
                        readonly property bool forbidden: model.status === 'no'
                        width: chosenList.width - 12
                        height: chosenBody.implicitHeight + 12
                        radius: 6
                        color: forbidden ? Qt.rgba(colours.warning.r, colours.warning.g, colours.warning.b, 0.14) : colours.card
                        border.color: forbidden ? colours.warning : colours.line
                        ColumnLayout {
                            id: chosenBody
                            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 6; leftMargin: 8; rightMargin: 2 }
                            spacing: 2
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 6
                                Rectangle { width: 8; height: 8; radius: 4; color: model.color || 'transparent' }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 0
                                    Label { textFormat: Text.PlainText
                                        Layout.fillWidth: true
                                        text: (model.section || '') + ' ' + (model.band || '')
                                        elide: Text.ElideRight
                                        font.pointSize: tsz.pt(9)
                                        font.bold: true
                                    }
                                    Label { textFormat: Text.PlainText
                                        Layout.fillWidth: true
                                        text: (model.ranges || '') + ' ' + qsTr("MHz") + ' \u00b7 ' + ruleNames.of(model.status, model.label)
                                        wrapMode: Text.Wrap
                                        font.pointSize: tsz.pt(9)
                                        font.family: colours.mono
                                        color: colours.muted
                                    }
                                }
                                ToolButton {
                                    text: '\u2715'
                                    Accessible.name: qsTr("Remove from the list")
                                    implicitHeight: 24
                                    implicitWidth: 28
                                    onClicked: Qt.callLater(root.setChosen, model.id, false)
                                }
                            }
                            Label { textFormat: Text.PlainText
                                objectName: 'bandWarning'
                                visible: parent.parent.forbidden
                                Layout.fillWidth: true
                                Layout.leftMargin: 14
                                Layout.rightMargin: 6
                                wrapMode: Text.Wrap
                                font.pointSize: tsz.pt(9)
                                color: colours.warning
                                text: '\u26a0 ' + qsTr("Not allowed in this country: scan it only to see interference")
                            }
                        }
                    }
                }
                Rectangle {
                    objectName: 'bandsPlan'
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.maximumHeight: planBody.implicitHeight + 20
                    Layout.minimumHeight: 48
                    radius: 8
                    color: colours.card
                    border.color: colours.line
                    Flickable {
                        anchors.fill: parent
                        anchors.margins: 10
                        clip: true
                        contentWidth: width
                        contentHeight: planBody.implicitHeight
                        boundsBehavior: Flickable.StopAtBounds
                        ScrollBar.vertical: ScrollBar { }
                        ColumnLayout {
                            id: planBody
                            width: parent.width
                            spacing: 6
                            Label { textFormat: Text.PlainText
                                text: root.info.count > 0
                                      ? qsTr("Scan plan: %1 range(s), about %2").arg(root.info.count).arg(root.timeText(root.info.seconds * root.passes))
                                        + (root.passes > 1 ? ' ' + qsTr("(Max hold: %1 passes)").arg(root.passes) : '')
                                        + (root.info.count > 1 ? ' ' + qsTr("(one continuous scan of the whole span would take %1)").arg(root.timeText(root.info.fullSeconds * root.passes)) : '')
                                      : qsTr("Tick the bands of the systems you bring.")
                                font.bold: true
                                font.pointSize: tsz.pt(9)
                                wrapMode: Text.Wrap
                                Layout.fillWidth: true
                            }
                            TextEdit {
                                Layout.fillWidth: true
                                visible: text !== ''
                                readOnly: true
                                selectByMouse: true
                                wrapMode: Text.Wrap
                                font.pointSize: tsz.pt(9)
                                font.family: colours.mono
                                color: colours.muted
                                text: root.info.text || ''
                            }
                        }
                    }
                }
                Item { Layout.fillHeight: true }
                Label { textFormat: Text.PlainText
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    font.pointSize: tsz.pt(9)
                    opacity: 0.8
                    text: qsTr("A guide for planning (data 2026-11), not a legal document: check with the regulator before the show.")
                }
            }
        }

        Flow {
            Layout.fillWidth: true
            spacing: 10
            Repeater {
                model: root.legendRows
                Row {
                    spacing: 4
                    Rectangle { width: 12; height: 12; radius: 2; color: modelData.color; anchors.verticalCenter: parent.verticalCenter }
                    Label { textFormat: Text.PlainText
                        text: ruleNames.of(modelData.status, modelData.label)
                        font.pointSize: tsz.pt(9)
                        ToolTip.visible: legendMouse.containsMouse
                        ToolTip.text: modelData.text
                        MouseArea { id: legendMouse; anchors.fill: parent; hoverEnabled: true }
                    }
                }
            }
        }
    }

    footer: RowLayout {
        spacing: 8
        Item { Layout.fillWidth: true }
        // Close on the left, the action on the right, as in every dialog
        Button {
            text: qsTr("Close")
            Layout.bottomMargin: 8
            onClicked: root.reject()
        }
        Button {
            id: scanBandsButton
            objectName: 'scanBandsButton'
            text: root.info.count > 1 ? qsTr("Scan these %1 ranges").arg(root.info.count) : qsTr("Scan this range")
            enabled: root.info.count > 0
            implicitHeight: 34
            leftPadding: 16; rightPadding: 16
            palette.buttonText: '#ffffff'
            background: PrimaryBackground { control: scanBandsButton }
            Layout.rightMargin: 10
            Layout.bottomMargin: 8
            onClicked: root.accept()
        }
    }

    onAccepted: {
        if (!(root.info.count > 0) || !root.config)
            return;
        root.config.scanRanges = root.info.count > 1 ? root.info.segments : '';
        root.config.startFreq = root.info.lo;
        root.config.endFreq = root.info.hi;
    }
}
