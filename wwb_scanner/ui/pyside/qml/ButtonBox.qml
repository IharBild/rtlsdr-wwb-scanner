import QtQuick 2.12
import QtQuick.Controls 2.12

// The buttons of every dialog in the order of the mockups: Cancel on the left, the action on
// the right, on every system (Qt takes the order from the system otherwise: OK first on Windows).
DialogButtonBox {
    buttonLayout: DialogButtonBox.GnomeLayout
}
