#!/bin/sh
# airspy.dll (x64) of the portable Windows build, from pinned sources.
# libusb and winpthreads are linked in: no other DLL and no Visual C++ runtime
# is needed. Needs git, autotools and gcc-mingw-w64-x86-64.
#
#   sh build_all.sh [work dir]      -> <work dir>/out/airspy.dll
#
# libairspy is v1.0.10, the version of the release DLL that ran on the owner's
# Airspy Mini (08.12 - 24.12.2026); libusb is the one of rtlsdr.dll (scanner-v8).
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=${1:-build-airspy}
AIRSPY_TAG=v1.0.10
AIRSPY_COMMIT=229d5a5045b890621cd9cc200a19b1541c6021ae
LIBUSB_TAG=v1.0.30
LIBUSB_COMMIT=87a55632db62c9bdc58cd31d3ccfa673f1bb017f
HOST=${HOST:-x86_64-w64-mingw32}

mkdir -p "$WORK"
cd "$WORK"
WORK=$(pwd)

fetch() {	# dir url tag commit
	[ -d "$1" ] || git clone -q --depth 1 --branch "$3" "$2" "$1"
	got=$(git -C "$1" rev-parse HEAD)
	if [ "$got" != "$4" ]; then
		echo "$1: $3 is $got, expected $4" >&2
		exit 1
	fi
}
fetch airspy-src https://github.com/airspy/airspyone_host "$AIRSPY_TAG" "$AIRSPY_COMMIT"
fetch libusb-src https://github.com/libusb/libusb "$LIBUSB_TAG" "$LIBUSB_COMMIT"

if [ ! -f libusb-win/lib/libusb-1.0.a ]; then
	(cd libusb-src && { ./autogen.sh >/dev/null 2>&1 || autoreconf -fi >/dev/null; }
	 ./configure -q --host="$HOST" --enable-static --disable-shared \
		--prefix="$WORK/libusb-win" && make -s && make -s install) >/dev/null
fi

SOURCE_DATE_EPOCH=$(git -C airspy-src log -1 --format=%ct)
export SOURCE_DATE_EPOCH
SRC=airspy-src/libairspy/src
mkdir -p out
"$HOST-windres" -D GCC_WINDRES -I "$SRC" -o out/airspy_res.o -i "$SRC/win32/airspy.rc"
"$HOST-gcc" -O2 -Wall -Wno-unused -Wno-pointer-sign -I"$SRC" -Ilibusb-win/include/libusb-1.0 \
	-shared -o out/airspy.dll "$SRC/airspy.c" "$SRC/iqconverter_float.c" \
	"$SRC/iqconverter_int16.c" out/airspy_res.o libusb-win/lib/libusb-1.0.a \
	-s -Wl,--no-insert-timestamp -static-libgcc -Wl,-Bstatic -lpthread -Wl,-Bdynamic
rm -f out/airspy_res.o

{
	echo "libairspy $AIRSPY_TAG $AIRSPY_COMMIT"
	echo "libusb $LIBUSB_TAG $LIBUSB_COMMIT"
	"$HOST-gcc" --version | head -1
	(cd out && sha256sum airspy.dll)
} > out/BUILD_INFO.txt
cat out/BUILD_INFO.txt
