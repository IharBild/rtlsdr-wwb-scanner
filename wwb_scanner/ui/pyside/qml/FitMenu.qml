import QtQuick 2.12
import QtQuick.Controls 2.12

// As wide as its longest item: the plain Menu is 200 px and cuts translations.
Menu {
    id: menu
    width: {
        var w = 200;
        for (var i = 0; i < menu.count; i++) {
            var item = menu.itemAt(i);
            if (item)
                w = Math.max(w, item.implicitContentWidth + item.leftPadding + item.rightPadding
                                + menu.leftPadding + menu.rightPadding);
        }
        return Math.ceil(w);
    }
}
