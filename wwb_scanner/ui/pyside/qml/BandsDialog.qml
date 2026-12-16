import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12

// V18 "Bands": choose your systems (Shure, Sennheiser) and the country;
// the next scan covers only the bands of these systems, and every band is
// marked with what the country allows there.
Dialog {
    id: root
    title: qsTr("Bands: your systems and the country")
    modal: true
    anchors.centerIn: Overlay.overlay
    width: Math.min(940, Overlay.overlay ? Overlay.overlay.width - 40 : 940)
    height: Math.min(660, Overlay.overlay ? Overlay.overlay.height - 40 : 660)
    padding: 10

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
                'label': r.label, 'color': String(r.color), 'detail': r.detail,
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
            Label { text: qsTr("Country:") }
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
            Label {
                Layout.fillWidth: true
                elide: Text.ElideRight
                font.pointSize: 8
                opacity: 0.8
                text: (root.info.regulator ? qsTr("Regulator: %1.").arg(root.info.regulator) + '  ' : '')
                      + qsTr("Source: %1").arg(root.info.source || '')
                      + (root.info.note ? '.  ' + root.info.note : '')
            }
        }

        RowLayout {
            Layout.fillWidth: true
            TextField {
                id: filterField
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

            Frame {
                Layout.preferredWidth: root.narrow ? 190 : 200
                Layout.maximumWidth: root.narrow ? 190 : 200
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
                            Label {
                                Layout.fillWidth: true
                                text: model.name || ''
                                elide: Text.ElideRight
                                font.bold: model.chosen > 0
                            }
                            Label {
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
                    section.property: 'section'
                    section.delegate: Label {
                        text: section
                        font.bold: true
                        topPadding: 6
                        leftPadding: 4
                        bottomPadding: 2
                    }
                    delegate: ItemDelegate {
                        width: sysList.width - 12
                        height: 30
                        padding: 0
                        onClicked: Qt.callLater(root.setChosen, model.id, !model.on)
                        // V22.15: while the list is rebuilt a row has no data for a moment
                        ToolTip.visible: hovered && !!model.detail
                        ToolTip.delay: 400
                        ToolTip.text: model.detail || ''
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 6
                            spacing: 6
                            BoxCheck {
                                checked: model.on
                                onClicked: Qt.callLater(root.setChosen, model.id, checked)
                            }
                            Label {
                                text: model.band || ''
                                Layout.preferredWidth: root.narrow ? 54 : 70
                                elide: Text.ElideRight
                                font.bold: model.on
                            }
                            Label {
                                // the frequencies are the point of the row: the unit
                                // goes first when the window is narrow
                                text: (model.ranges || '') + (root.narrow ? '' : ' MHz')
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
                                Label {
                                    id: badge
                                    anchors.centerIn: parent
                                    text: model.status ? ruleNames.icon(model.status) + ' ' + ruleNames.of(model.status, model.label)
                                                       : model.label || ''
                                    color: colours.onColour(model.color || '#6f7680')
                                    font.pointSize: 9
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
                    Label {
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
                    Layout.preferredHeight: Math.min(contentHeight, 130)
                    clip: true
                    model: chosenModel
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { }
                    delegate: RowLayout {
                        width: chosenList.width - 12
                        spacing: 4
                        Rectangle { width: 4; height: 18; radius: 2; color: model.color || 'transparent' }
                        Label {
                            Layout.fillWidth: true
                            text: (model.section || '') + ' ' + (model.band || '')
                            elide: Text.ElideRight
                            font.pointSize: 9
                        }
                        ToolButton {
                            text: '\u2715'
                            implicitHeight: 24
                            implicitWidth: 28
                            onClicked: Qt.callLater(root.setChosen, model.id, false)
                        }
                    }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: colours.line }
                Label {
                    text: root.info.count > 0
                          ? qsTr("Scan plan: %1 range(s), about %2").arg(root.info.count).arg(root.timeText(root.info.seconds * root.passes))
                            + (root.passes > 1 ? ' ' + qsTr("(Max hold: %1 passes)").arg(root.passes) : '')
                            + (root.info.count > 1 ? ' ' + qsTr("(one continuous scan of the whole span would take %1)").arg(root.timeText(root.info.fullSeconds * root.passes)) : '')
                          : qsTr("Tick the bands of the systems you bring.")
                    font.bold: true
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
                ScrollView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    TextArea {
                        readOnly: true
                        selectByMouse: true
                        wrapMode: Text.Wrap
                        font.pointSize: 8
                        text: root.info.text || ''
                    }
                }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    font.pointSize: 8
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
                    Label {
                        text: ruleNames.of(modelData.status, modelData.label)
                        font.pointSize: 9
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
            highlighted: true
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
