import QtQuick 2.12

// "how long ago" for a time in seconds since 1970; '' when the time is not known
QtObject {
    function of(when, now) {
        if (!(when > 0))
            return '';
        var minutes = Math.floor(Math.max(0, now - when) / 60);
        if (minutes < 1)
            return qsTr("just now");
        if (minutes < 60)
            return qsTr("%1 min ago").arg(minutes);
        if (minutes < 48 * 60)
            return qsTr("%1 h ago").arg(Math.floor(minutes / 60));
        return qsTr("%1 days ago").arg(Math.floor(minutes / 1440));
    }
}
