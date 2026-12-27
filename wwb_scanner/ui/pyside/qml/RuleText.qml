import QtQuick 2.12

// the short name and the mark of a rule of the country (statuses of bands.py)
QtObject {
    function of(status, fallback) {
        switch (status) {
        case 'free': return qsTr("Licence-free");
        case 'light': return qsTr("Registration");
        case 'allowed': return qsTr("Allowed");
        case 'licence': return qsTr("Licence");
        case 'limited': return qsTr("Limited");
        case 'no': return qsTr("Not allowed");
        case 'unknown': return qsTr("Rule unknown");
        }
        return fallback || '';
    }
    function icon(status) {
        return status === 'no' ? '\u2715' : status === 'licence' || status === 'limited' ? '!'
               : status === 'unknown' ? '?' : '\u2713';
    }
}
