#!/bin/sh
# wwb_usb_driver.exe (x64): the WinUSB driver installer of the portable build,
# from pinned sources. Needs git, gcc and gcc-mingw-w64-x86-64.
#
#   sh build_all.sh [work dir]      -> <work dir>/out/wwb_usb_driver.exe
#
# libwdi is patched (patches/0001): WinUSB is the one that is part of Windows
# 10 and 11, so no Microsoft WDK files and no co-installers go into the program
# (they were needed for Windows 7 and Vista only).
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=${1:-build-usb}
LIBWDI_COMMIT=30df0c0e051b0132c4b9ebed8c054bc8eb3aaaec
HOST=${HOST:-x86_64-w64-mingw32}

mkdir -p "$WORK"
cd "$WORK"
WORK=$(pwd)
[ -d libwdi-src ] || git clone -q -c core.autocrlf=false https://github.com/pbatard/libwdi libwdi-src
git -C libwdi-src -c core.autocrlf=false checkout -q -f "$LIBWDI_COMMIT"
git -C libwdi-src apply --ignore-whitespace "$HERE"/patches/*.patch

SOURCE_DATE_EPOCH=$(git -C libwdi-src log -1 --format=%ct)
export SOURCE_DATE_EPOCH
rm -rf obj out
mkdir -p obj out

cat > obj/config.h <<'CONF'
#define INBOX_WINUSB 1
#define OPT_M64 1
#define WDF_VER 1011
#define ENABLE_LOGGING 1
#define _GNU_SOURCE
CONF
SRC=libwdi-src/libwdi
CFLAGS="-O2 -w -Iobj -I$SRC -DWINVER=0x0601 -D_WIN32_WINNT=0x0601 -D_WIN32_IE=0x0700 -DCOBJMACROS"
LDREPRO="-s -Wl,--no-insert-timestamp -static"

# the small program libwdi starts to install the driver; it is embedded
"$HOST-gcc" $CFLAGS -D_WIN64 -o obj/installer_x64.exe "$SRC/installer.c" $LDREPRO \
	-lsetupapi -lnewdev -lole32
# embedder runs here (not on Windows) and writes embedded.h
cp "$SRC/embedder.c" "$SRC/embedder.h" "$SRC/embedder_files.h" obj/
cp "$SRC"/*.inf.in "$SRC"/*.cat.in obj/
(cd obj && gcc -w -I. embedder.c -o embedder && ./embedder embedded.h >/dev/null)
# embedder stores the dates of the files: a fixed one gives the same program every time
sed -i -E "s/INT64_C\([0-9]+\), file_/INT64_C($SOURCE_DATE_EPOCH), file_/" obj/embedded.h
grep -q 'installer_x64.exe' obj/embedded.h
grep -q 'winusb.inf.in' obj/embedded.h

"$HOST-windres" -I "$HERE" "$HERE/wwb_usb_driver.rc" -O coff -o obj/res.o
"$HOST-gcc" $CFLAGS -o out/wwb_usb_driver.exe "$HERE/wwb_usb_driver.c" \
	"$SRC/logging.c" "$SRC/tokenizer.c" "$SRC/vid_data.c" "$SRC/pki.c" \
	"$SRC/libwdi_dlg.c" "$SRC/libwdi.c" obj/res.o $LDREPRO \
	-lsetupapi -lole32 -lntdll

{
	echo "libwdi $LIBWDI_COMMIT + patches/0001"
	"$HOST-gcc" --version | head -1
	(cd out && sha256sum wwb_usb_driver.exe)
} > out/BUILD_INFO.txt
cat out/BUILD_INFO.txt
