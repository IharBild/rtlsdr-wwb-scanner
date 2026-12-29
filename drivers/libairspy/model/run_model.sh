#!/bin/sh
# Test of the patched airspy.c on a libusb model (Linux, gcc). No hardware.
#   sh run_model.sh <airspy source dir made by ../build_all.sh> <libusb source dir>
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$1/libairspy/src
OUT=$(mktemp -d)
gcc -O1 -Wall -Wno-unused -Wno-pointer-sign -I"$SRC" -I"$2/libusb" -o "$OUT/test" \
	"$HERE/test_raw_io.c" "$HERE/mock_libusb.c" "$SRC/airspy.c" \
	"$SRC/iqconverter_float.c" "$SRC/iqconverter_int16.c" -lpthread -lm
"$OUT/test"
rm -rf "$OUT"
