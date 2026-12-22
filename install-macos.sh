#!/bin/bash
# WWB Scanner: one-command installer for macOS (Apple silicon and Intel).
#
#   curl -fsSL https://raw.githubusercontent.com/IharBild/rtlsdr-wwb-scanner/v4-fixes/install-macos.sh | bash
#
# Run it again to update. Remove everything with the same pipe and  bash -s -- --uninstall
# at the end (or  bash install-macos.sh --uninstall  from a saved copy).
#
# What it does, all inside ~/WWB-Scanner and ~/Applications (no sudo, no Homebrew):
#   1. checks the Mac;
#   2. gets uv (one program, from its GitHub release, checksum checked) and with it the newest
#      Python this macOS can run (3.15 on macOS 14+, 3.14 on 13, 3.13 on 12) for its architecture;
#   3. puts in the scanner's librtlsdr (drivers/rtlsdr-scanner-v8): the ready-made one for this
#      architecture, built by CI with libusb 1.0.30 (the version of the Windows DLL) inside and
#      checked against its checksum, so that no compiler is needed. If it is missing, or with
#      WWB_BUILD_DRIVER=1, the library is built from the sources on this Mac (then Apple's
#      Command Line Tools are needed: compiler and git);
#   4. installs the program, runs its self-test and makes "WWB Scanner" in ~/Applications.
# Scans and settings stay in ~/wwb_scanner_data; neither update nor uninstall touches them.
#
# Not checked on a Mac with a dongle (docs/macos-todo.md). Settings, for tests and special cases:
#   WWB_REF=<tag or branch>   what to install (default: the branch below; a tag like v23.2 fixes the version)
#   WWB_BUILD_DRIVER=1        build the dongle library here instead of taking the ready-made one
#   WWB_HOME=<folder>         install folder (default ~/WWB-Scanner)
set -euo pipefail

REPO=IharBild/rtlsdr-wwb-scanner
REF=${WWB_REF:-v4-fixes}
HOME_DIR=${WWB_HOME:-$HOME/WWB-Scanner}
APP_DIR=${WWB_APP_DIR:-$HOME/Applications}
APP="$APP_DIR/WWB Scanner.app"
# Fixed versions (22.12.2026): the program installs the same way years later. Python packages:
# constraints.txt of the downloaded source.
UV_VERSION=0.14.0
UV_SHA256_ARM64=9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1
UV_SHA256_X86_64=07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45
# newest Python and Qt each macOS can run (tests/test_packaging_versions.py runs this function)
pick_versions() {
    if [ "$1" -ge 14 ]; then PYTHON_VERSION=3.15.3; QT_VERSION=6.12.1
    elif [ "$1" -ge 13 ]; then PYTHON_VERSION=3.14.11; QT_VERSION=6.11.3
    else PYTHON_VERSION=3.13.18; QT_VERSION=6.9.3
    fi
}
LIBUSB_VERSION=1.0.30
LIBUSB_SHA256=fea36f34f9156400209595e300840767ab1a385ede1dc7ee893015aea9c6dbaf
LIBUSB_URL=https://github.com/libusb/libusb/releases/download/v$LIBUSB_VERSION/libusb-$LIBUSB_VERSION.tar.bz2
export MACOSX_DEPLOYMENT_TARGET=11.0

say()  { printf '\n==> %s\n' "$*"; }
fail() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

if [ "${1:-}" = "--uninstall" ]; then
    rm -rf "$APP" "$HOME_DIR"
    echo "Removed $APP and $HOME_DIR. Scans and settings in ~/wwb_scanner_data were left as they are."
    exit 0
fi
[ $# -eq 0 ] || fail "unknown option: $1 (the only option is --uninstall)"

# ---------------------------------------------------------------- 1. the Mac
[ "$(uname -s)" = "Darwin" ] || fail "this installer is for macOS (Linux: docs/INSTALL.md)"
ARCH=$(uname -m)
case "$ARCH" in
    arm64|x86_64) ;;
    *) fail "unknown processor type: $ARCH" ;;
esac
OS_MAJOR=$(sw_vers -productVersion | cut -d. -f1)
# 12: the oldest macOS PySide6 has a build for (6.8-6.9). macOS 12 and 13 get an older Qt than newer ones.
[ "$OS_MAJOR" -ge 12 ] || fail "macOS 12 or newer is needed (this Mac has $(sw_vers -productVersion))"
pick_versions "$OS_MAJOR"
if [ "$ARCH" = "x86_64" ] && [ "$(sysctl -n sysctl.proxy_translated 2>/dev/null || echo 0)" = "1" ]; then
    echo "Note: this Terminal runs under Rosetta, so the Intel version is installed."
    echo "      It works; for the native version start Terminal without 'Open using Rosetta'."
fi
echo "macOS $(sw_vers -productVersion), $ARCH, install folder $HOME_DIR"

# ---------------------------------------------------------------- 2. uv and Python
mkdir -p "$HOME_DIR"/{work,tools}
UV="$HOME_DIR/tools/uv"
# an older uv of an earlier install does not know this Python: replaced
if [ ! -x "$UV" ] || [ "$("$UV" --version 2>/dev/null | awk '{print $2}')" != "$UV_VERSION" ]; then
    say "Downloading uv $UV_VERSION (it installs Python for this Mac)"
    case "$ARCH" in
        arm64) UV_TARGET=aarch64-apple-darwin; want=$UV_SHA256_ARM64 ;;
        *) UV_TARGET=x86_64-apple-darwin; want=$UV_SHA256_X86_64 ;;
    esac
    curl -fsSL -o "$HOME_DIR/work/uv.tar.gz" \
        "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$UV_TARGET.tar.gz"
    got=$(shasum -a 256 "$HOME_DIR/work/uv.tar.gz" | cut -d' ' -f1)
    [ "$got" = "$want" ] || fail "uv download has the wrong checksum ($got), stopped"
    tar -xzf "$HOME_DIR/work/uv.tar.gz" -C "$HOME_DIR/work"
    cp "$HOME_DIR/work/uv-$UV_TARGET/uv" "$UV"
    chmod +x "$UV"
fi
export UV_PYTHON_INSTALL_DIR="$HOME_DIR/python"      # Python lives inside the install folder
export UV_CACHE_DIR="$HOME_DIR/work/uv-cache"

say "Python $PYTHON_VERSION"
"$UV" venv --clear --python "$PYTHON_VERSION" "$HOME_DIR/venv" >/dev/null
VENV_PY="$HOME_DIR/venv/bin/python"
"$VENV_PY" -c 'import platform; print("Python", platform.python_version(), platform.machine())'

# ---------------------------------------------------------------- source of the program
say "Downloading the scanner ($REF)"
SRC="$HOME_DIR/work/src"
rm -rf "$SRC"; mkdir -p "$SRC"
curl -fsSL "https://github.com/$REPO/archive/$REF.tar.gz" | tar -xz -C "$SRC" --strip-components=1
[ -f "$SRC/setup.cfg" ] || fail "the download of $REF does not look like the scanner"
# the tested versions of the packages; Qt by the version of macOS (a tag without the file: no pins)
PINS="$HOME_DIR/work/constraints.txt"
: > "$PINS"
if [ -f "$SRC/constraints.txt" ]; then
    grep -v -i -E '^(pyside6|shiboken6)' "$SRC/constraints.txt" > "$PINS"
    printf 'PySide6-Essentials==%s\nPySide6-Addons==%s\n' "$QT_VERSION" "$QT_VERSION" >> "$PINS"
fi

# the compiler and git, from the Command Line Tools or from Xcode (xcrun finds either); only the
# build from source needs them
need_compiler() {
    if ! xcode-select -p >/dev/null 2>&1 || ! xcrun --find clang >/dev/null 2>&1 \
            || ! xcrun --find git >/dev/null 2>&1; then
        echo "xcode-select -p: $(xcode-select -p 2>&1 || true)" >&2
        echo "clang: $(xcrun --find clang 2>&1 || true); git: $(xcrun --find git 2>&1 || true)" >&2
        xcode-select --install >/dev/null 2>&1 || true
        fail "Apple's Command Line Tools (the C compiler) are not installed. A window from Apple has
opened: press Install, wait until it finishes (a few minutes), then run this command again."
    fi
}

# ---------------------------------------------------------------- 3. the dongle library
# Ready-made (built by CI, in the repository with its checksums: drivers/rtlsdr-scanner-v8/macos-*):
# nothing to compile, no Command Line Tools needed. WWB_BUILD_DRIVER=1 builds it from source
# instead (the same sources and libusb 1.0.30 as the Windows DLL); so does a missing ready-made file.
DRIVER_DIR="$SRC/drivers/rtlsdr-scanner-v8"
PREBUILT="$DRIVER_DIR/macos-$ARCH/librtlsdr.dylib"
LIB="$HOME_DIR/venv/lib/rtlsdr-scanner/librtlsdr.dylib"
LIBUSB_ROOT="$HOME_DIR/work/libusb-root"

build_driver() {
    need_compiler
    if [ ! -f "$LIBUSB_ROOT/lib/libusb-1.0.a" ]; then
        say "Building libusb $LIBUSB_VERSION"
        tarball="$HOME_DIR/work/libusb.tar.bz2"
        curl -fsSL -o "$tarball" "$LIBUSB_URL"
        got=$(shasum -a 256 "$tarball" | cut -d' ' -f1)
        [ "$got" = "$LIBUSB_SHA256" ] || fail "libusb download has the wrong checksum ($got), stopped"
        rm -rf "$HOME_DIR/work/libusb-$LIBUSB_VERSION"
        tar -xjf "$tarball" -C "$HOME_DIR/work"
        (
            cd "$HOME_DIR/work/libusb-$LIBUSB_VERSION"
            ./configure --disable-shared --enable-static --with-pic --prefix="$LIBUSB_ROOT" >/dev/null
            make -j"$(sysctl -n hw.ncpu)" >/dev/null
            make install >/dev/null
        )
    fi

    say "Building the dongle library (about a minute)"
    "$UV" venv --clear --python "$PYTHON_VERSION" "$HOME_DIR/work/build-venv" >/dev/null
    "$UV" pip install --quiet --python "$HOME_DIR/work/build-venv/bin/python" -c "$PINS" cmake
    CMAKE="$HOME_DIR/work/build-venv/bin/cmake"
    BUILD="$HOME_DIR/work/build-driver"
    rm -rf "$BUILD"
    "$CMAKE" -S "$SRC/drivers/rtlsdr-scanner-v8" -B "$BUILD" \
        -DLIBUSB_ROOT="$LIBUSB_ROOT" -DLIBUSB_ROOT_VERSION="$LIBUSB_VERSION" >/dev/null
    "$CMAKE" --build "$BUILD" >/dev/null
    "$CMAKE" --install "$BUILD" --prefix "$HOME_DIR/venv" >/dev/null
}

say "The dongle library"
if [ -z "${WWB_BUILD_DRIVER:-}" ] && [ -f "$PREBUILT" ]; then
    echo "ready-made library for $ARCH (checked against drivers/rtlsdr-scanner-v8/macos-SHA256SUMS.txt)"
    want=$(grep " macos-$ARCH/librtlsdr.dylib\$" "$DRIVER_DIR/macos-SHA256SUMS.txt" || true)
    [ -n "$want" ] || fail "macos-SHA256SUMS.txt has no line for macos-$ARCH/librtlsdr.dylib"
    (cd "$DRIVER_DIR" && echo "$want" | shasum -a 256 -c - >/dev/null) \
        || fail "the ready-made library does not match its checksum, stopped"
    mkdir -p "$(dirname "$LIB")"
    cp "$PREBUILT" "$LIB"
else
    echo "building from source (about a minute)"
    build_driver
fi
[ -f "$LIB" ] || fail "the dongle library is missing"
# no "| grep -q" here: with pipefail the early end of grep can count as a failure of the pipe
LIB_ARCHS=$(lipo -archs "$LIB")
case " $LIB_ARCHS " in
    *" $ARCH "*) ;;
    *) fail "the dongle library is not built for $ARCH ($LIB_ARCHS)" ;;
esac
# the finished library may depend only on macOS itself (libusb is inside it)
OUTSIDE=$(otool -L "$LIB" | tail -n +2 | awk '{print $1}' \
    | grep -v -E '^(/usr/lib/|/System/Library/)|librtlsdr\.dylib$' || true)
if [ -n "$OUTSIDE" ]; then
    otool -L "$LIB" >&2
    fail "the dongle library needs a file outside macOS (listed above)"
fi

# ---------------------------------------------------------------- 4. the program
say "Installing the program (downloads the Qt libraries, about 200 MB)"
"$UV" pip install --quiet --python "$VENV_PY" -c "$PINS" "$SRC"

say "Self-test (no dongle needed)"
if ! QT_QPA_PLATFORM=offscreen "$HOME_DIR/venv/bin/wwb_scanner-ui" --selftest; then
    fail "the self-test found problems (text above). Send it to the maintainer: github.com/$REPO/issues"
fi

say "Making the program icon in $APP_DIR"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
# caffeinate -i: the Mac does not go to idle sleep while the program runs (a scan takes minutes)
cat > "$APP/Contents/MacOS/wwb-scanner" <<EOF
#!/bin/bash
exec /usr/bin/caffeinate -i "$HOME_DIR/venv/bin/wwb_scanner-ui" "\$@"
EOF
chmod +x "$APP/Contents/MacOS/wwb-scanner"
cp "$SRC/tools/macos/AppIcon.icns" "$APP/Contents/Resources/AppIcon.icns" 2>/dev/null || true
cat > "$APP/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>WWB Scanner</string>
  <key>CFBundleDisplayName</key><string>WWB Scanner</string>
  <key>CFBundleIdentifier</key><string>io.github.iharbild.wwb-scanner</string>
  <key>CFBundleExecutable</key><string>wwb-scanner</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
EOF
touch "$APP"

rm -rf "$SRC" "$HOME_DIR/work/build-driver" "$HOME_DIR/work/build-venv" "$HOME_DIR/work/libusb-$LIBUSB_VERSION"

cat <<EOF

Done. Start "WWB Scanner" from $APP_DIR (or: open "$APP").
The app is made on this Mac, so macOS does not ask for permission to open it.
No driver is needed for the dongle on a Mac. Before you plug it into an antenna cable:
no DC voltage on the coax (see the manual, Help menu).
Update: run the same command again.  Remove: bash install-macos.sh --uninstall (saved copy of this script)
EOF
