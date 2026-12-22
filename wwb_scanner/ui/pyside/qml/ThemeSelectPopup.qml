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
    Label { text: qsTr("TV channels on the graph") }
    ComboBox {
        id: tvCombo
        Layout.preferredWidth: 220
        model: ['Europe (8 MHz, ch 21-69)', 'USA (6 MHz, ch 14-83)', 'Off']
        property var values: ['EU', 'US', 'off']
        currentIndex: Math.max(0, values.indexOf(root.tvPlan))
        onActivated: function(index) { root.tvPlan = values[index] }
    }
    BoxCheck {
        text: qsTr("Mark the dongle's own spurs (k x 14.4 MHz)")
        checked: root.showSpurs
        onToggled: root.showSpurs = checked
    }
    }


    footer: ButtonBox {}


    standardButtons: Dialog.Ok | Dialog.Cancel

    onAccepted: root.close()
    onRejected: root.close()
}
