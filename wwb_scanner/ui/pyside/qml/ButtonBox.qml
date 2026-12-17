import QtQuick 2.12
import QtQuick.Controls 2.12

// The buttons of every dialog in the order of the mockups: Cancel on the left, the action on
// the right, on every system (Qt takes the order from the system otherwise: OK first on Windows).
DialogButtonBox {
    id: box
    buttonLayout: DialogButtonBox.GnomeLayout
    // The words come from the program, not from Qt. Qt has none in Belarusian, the portable builds
    // leave its files out (every language got "Yes", "OK", "Close"), and it never asked again when
    // the language changed. false: the dialog names its buttons itself.
    property bool ownWords: true
    function nameButtons() {
        if (!ownWords)
            return;
        var b = standardButton(DialogButtonBox.Ok);
        if (b) b.text = Qt.binding(function() { return qsTr("OK") });
        b = standardButton(DialogButtonBox.Cancel);
        if (b) b.text = Qt.binding(function() { return qsTr("Cancel") });
        b = standardButton(DialogButtonBox.Close);
        if (b) b.text = Qt.binding(function() { return qsTr("Close") });
        b = standardButton(DialogButtonBox.Yes);
        if (b) b.text = Qt.binding(function() { return qsTr("Yes") });
    }
    onStandardButtonsChanged: nameButtons()
    Component.onCompleted: nameButtons()
}
