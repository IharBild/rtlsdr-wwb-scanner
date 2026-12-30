// Copyright (c) 2019 Matthew Reid. Changed since 2026-11-04 by IharBild and contributors, see CHANGELOG.md.
// SPDX-License-Identifier: GPL-2.0-only
import QtQuick 2.0
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import WwbCompat 1.0


AppDialog {
    id: root
    title: qsTr("Theme")
    modal: true
    anchors.centerIn: Overlay.overlay
    property bool darkWindow: true
    property alias tvPlan: settings.tvPlan
    property alias showSpurs: settings.showSpurs

    // the country of Bands can change it too
    onTvPlanChanged: tvCombo.currentIndex = Math.max(0, tvCombo.values.indexOf(root.tvPlan))

    WwbSettings {
        id: settings
        category: 'User Interface'
        property string tvPlan: 'EU'
        property bool showSpurs: true
    }

    ColumnLayout {
    Switch {
        id: darkSwitch
        text: qsTr("Dark window")
        checked: root.darkWindow
        onToggled: root.darkWindow = checked
    }
    Label { textFormat: Text.PlainText; text: qsTr("TV channels on the graph") }
    ComboBox {
        id: tvCombo
        Layout.preferredWidth: 220
        model: ['Europe (8 MHz, ch 21-69)', 'USA (6 MHz, ch 14-83)', 'Off']
        property var values: ['EU', 'US', 'off']
        currentIndex: Math.max(0, values.indexOf(root.tvPlan))
        onActivated: function(index) { root.tvPlan = values[index] }
    }
    }


    footer: ButtonBox {}


    standardButtons: Dialog.Ok | Dialog.Cancel

    // the switches act at once (the window is looked at while they are changed): Cancel and Esc put back
    // what was there when the window was opened (audit of the windows 27.12.2026, D13)
    property var atOpen: null
    property bool kept: false
    onAboutToShow: {
        root.kept = false;
        root.atOpen = {'dark': root.darkWindow, 'tvPlan': root.tvPlan};
    }
    onAccepted: {
        root.kept = true;
        root.close();
    }
    onRejected: root.close()
    onClosed: {
        if (!root.kept && root.atOpen) {
            root.darkWindow = root.atOpen.dark;
            root.tvPlan = root.atOpen.tvPlan;
        }
        root.atOpen = null;
    }
}
