#!/bin/sh
# airspy.dll (x64) of the portable Windows build, from pinned sources.
# libusb and winpthreads are linked in. Needs git, autotools and
# gcc-mingw-w64-x86-64; network access to github.com.
#
#   sh build_all.sh [work dir]      -> <work dir>/out/airspy.dll
#
# Sources:
#   airspyone_host master fc61ab6 (control transfer timeout, stream fixes),
#   but iqconverter_*.[ch] of the release v1.0.10: since 11.06.2025 master has
#   these files under a licence that forbids redistribution outside Airspy
#   products. The release files are MIT, the code for x86_64 is the same.
#   patches/0001: WinUSB RAW_IO, off unless WWB_AIRSPY_RAW_IO=1.
#   libusb v1.0.30.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=${1:-build-airspy}
AIRSPY_COMMIT=fc61ab6be57ed61f0e2bdd9c6dfae74cacef57d0
MIT_TAG=v1.0.10
MIT_COMMIT=229d5a5045b890621cd9cc200a19b1541c6021ae
LIBUSB_TAG=v1.0.30
LIBUSB_COMMIT=87a55632db62c9bdc58cd31d3ccfa673f1bb017f
HOST=${HOST:-x86_64-w64-mingw32}

mkdir -p "$WORK"
cd "$WORK"
WORK=$(pwd)

[ -d airspy-src ] || git clone -q https://github.com/airspy/airspyone_host airspy-src
[ "$(git -C airspy-src rev-parse "$MIT_TAG^{commit}")" = "$MIT_COMMIT" ] || {
	echo "airspyone_host $MIT_TAG is not $MIT_COMMIT" >&2; exit 1; }
git -C airspy-src checkout -qf "$AIRSPY_COMMIT"
git -C airspy-src checkout -q "$MIT_TAG" -- libairspy/src/iqconverter_float.c \
	libairspy/src/iqconverter_float.h libairspy/src/iqconverter_int16.c \
	libairspy/src/iqconverter_int16.h
if grep -l 'exclusively as part' airspy-src/libairspy/src/*.[ch]; then
	echo "restricted licence text in the sources above" >&2
	exit 1
fi
git -C airspy-src apply --whitespace=nowarn "$HERE"/patches/*.patch

[ -d libusb-src ] || git clone -q --depth 1 --branch "$LIBUSB_TAG" https://github.com/libusb/libusb libusb-src
[ "$(git -C libusb-src rev-parse HEAD)" = "$LIBUSB_COMMIT" ] || {
	echo "libusb $LIBUSB_TAG is not $LIBUSB_COMMIT" >&2; exit 1; }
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
	echo "airspyone_host $AIRSPY_COMMIT"
	echo "iqconverter_* of airspyone_host $MIT_TAG $MIT_COMMIT"
	echo "libusb $LIBUSB_TAG $LIBUSB_COMMIT"
	"$HOST-gcc" --version | head -1
	(cd out && sha256sum airspy.dll)
} > out/BUILD_INFO.txt
cat out/BUILD_INFO.txt
