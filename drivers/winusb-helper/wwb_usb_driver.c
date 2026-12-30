/*
 * wwb_usb_driver.exe - gives an RTL-SDR dongle the WinUSB driver of Windows,
 * the step that is otherwise done by hand in Zadig. A program of its own that
 * comes with rtlsdr-wwb-scanner. SPDX-License-Identifier: GPL-2.0-or-later
 * ("or later" because libwdi goes only with version 3); built with libwdi
 * (LGPL-3.0-or-later, https://github.com/pbatard/libwdi), see build_all.sh.
 *
 *   wwb_usb_driver.exe [--quiet] [--log FILE] [--list]
 *
 * Only the RTL2832U receiver interface is touched: VID 0BDA, PID 2838 or 2832,
 * interface 0 of a composite device. Nothing else can be chosen.
 *   (no --quiet)  asks before the change and shows the result in a window
 *   --list        only reports what is plugged in, changes nothing
 *
 * Exit codes: see the list below; wwb_scanner/usb_driver.py has the same one.
 */
#include <windows.h>
#include <objbase.h>
#include <shellapi.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "libwdi.h"

enum {
	RC_OK = 0,		/* installed */
	RC_ALREADY = 1,		/* a libusb driver is already there */
	RC_NO_DONGLE = 2,	/* no RTL-SDR dongle plugged in */
	RC_NOT_ADMIN = 3,	/* no administrator rights */
	RC_FAILED = 4,		/* Windows refused: see the log */
	RC_CANCELLED = 5,	/* the question was answered with Cancel */
	RC_USAGE = 6
};

#define TITLE "WWB Scanner: USB driver"
#define INF_NAME "wwb_rtlsdr.inf"

static FILE *log_file;

static void say(const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
	putchar('\n');
	fflush(stdout);
	if (log_file) {
		va_start(ap, fmt);
		vfprintf(log_file, fmt, ap);
		va_end(ap);
		fputc('\n', log_file);
		fflush(log_file);
	}
}

static int is_rtl_receiver(const struct wdi_device_info *d)
{
	return d->vid == 0x0BDA && (d->pid == 0x2838 || d->pid == 0x2832) &&
	       (!d->is_composite || d->mi == 0);
}

/* drivers librtlsdr can open the dongle with */
static int is_usable_driver(const char *service)
{
	return service && (!_stricmp(service, "WinUSB") || !_stricmp(service, "libusbK") ||
			   !_stricmp(service, "libusb0"));
}

static int is_admin(void)
{
	SID_IDENTIFIER_AUTHORITY nt = SECURITY_NT_AUTHORITY;
	PSID group = NULL;
	BOOL member = FALSE;

	if (AllocateAndInitializeSid(&nt, 2, SECURITY_BUILTIN_DOMAIN_RID, DOMAIN_ALIAS_RID_ADMINS,
				     0, 0, 0, 0, 0, 0, &group)) {
		if (!CheckTokenMembership(NULL, group, &member))
			member = FALSE;
		FreeSid(group);
	}
	return member;
}

/* A new folder with a random name in %SystemRoot%\Temp for the driver files:
 * other programs of the user can not list that folder, so they can not put
 * anything next to the installer that runs with administrator rights. */
static int make_work_dir(char *out, size_t size)
{
	char windows[MAX_PATH];
	GUID g;
	int n;

	if (!GetSystemWindowsDirectoryA(windows, sizeof(windows)) || CoCreateGuid(&g) != S_OK)
		return 0;
	n = snprintf(out, size, "%s\\Temp\\wwb-usb-%08lx%04x%04x%02x%02x%02x%02x%02x%02x%02x%02x",
		     windows, (unsigned long)g.Data1, g.Data2, g.Data3, g.Data4[0], g.Data4[1],
		     g.Data4[2], g.Data4[3], g.Data4[4], g.Data4[5], g.Data4[6], g.Data4[7]);
	return n > 0 && (size_t)n < size && CreateDirectoryA(out, NULL);
}

static void remove_tree(const char *dir)
{
	char pattern[MAX_PATH], path[MAX_PATH];
	WIN32_FIND_DATAA f;
	HANDLE h;

	snprintf(pattern, sizeof(pattern), "%s\\*", dir);
	h = FindFirstFileA(pattern, &f);
	if (h != INVALID_HANDLE_VALUE) {
		do {
			if (!strcmp(f.cFileName, ".") || !strcmp(f.cFileName, ".."))
				continue;
			snprintf(path, sizeof(path), "%s\\%s", dir, f.cFileName);
			if (f.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)
				remove_tree(path);
			else
				DeleteFileA(path);
		} while (FindNextFileA(h, &f));
		FindClose(h);
	}
	RemoveDirectoryA(dir);
}

static int install(struct wdi_device_info *dev)
{
	struct wdi_options_prepare_driver prepare;
	char dir[MAX_PATH], vendor[] = "Realtek";
	int r;

	if (!make_work_dir(dir, sizeof(dir))) {
		say("can not make a work folder (error %lu)", GetLastError());
		return RC_FAILED;
	}
	memset(&prepare, 0, sizeof(prepare));
	prepare.driver_type = WDI_WINUSB;
	prepare.vendor_name = vendor;
	r = wdi_prepare_driver(dev, dir, INF_NAME, &prepare);
	say("prepare: %s", wdi_strerror(r));
	if (r == WDI_SUCCESS) {
		r = wdi_install_driver(dev, dir, INF_NAME, NULL);
		say("install: %s", wdi_strerror(r));
	}
	remove_tree(dir);
	return r == WDI_SUCCESS ? RC_OK : RC_FAILED;
}

static int finish(int rc, int quiet, const char *text)
{
	say("%s", text);
	say("result %d", rc);
	if (!quiet)
		MessageBoxA(NULL, text, TITLE, MB_OK |
			    (rc <= RC_ALREADY ? MB_ICONINFORMATION : MB_ICONWARNING));
	if (log_file)
		fclose(log_file);
	return rc;
}

/* --log FILE: taken from the wide command line, so that a folder with letters
 * outside the code page works; only a *.log file is opened */
static FILE *open_log(void)
{
	int n = 0, i;
	wchar_t **args = CommandLineToArgvW(GetCommandLineW(), &n);
	FILE *f = NULL;

	for (i = 1; args && i + 1 < n; i++) {
		if (!wcscmp(args[i], L"--log")) {
			size_t len = wcslen(args[i + 1]);
			if (len > 4 && !_wcsicmp(args[i + 1] + len - 4, L".log"))
				f = _wfopen(args[i + 1], L"a");
			break;
		}
	}
	if (args)
		LocalFree(args);
	return f;
}

int main(int argc, char **argv)
{
	struct wdi_options_create_list create;
	struct wdi_device_info *list = NULL, *d, *target = NULL;
	int quiet = 0, list_only = 0, found = 0, usable = 0, i, r, rc;

	/* this program runs with administrator rights from a folder the user can
	 * write to: libraries loaded by name come from System32 only */
	SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32);
	log_file = open_log();

	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--quiet")) {
			quiet = 1;
		} else if (!strcmp(argv[i], "--list")) {
			list_only = quiet = 1;
		} else if (!strcmp(argv[i], "--log") && i + 1 < argc) {
			i++;
		} else {
			printf("usage: wwb_usb_driver.exe [--quiet] [--log FILE] [--list]\n");
			return RC_USAGE;
		}
	}

	memset(&create, 0, sizeof(create));
	create.list_all = TRUE;
	create.trim_whitespaces = TRUE;
	r = wdi_create_list(&list, &create);
	if (r != WDI_SUCCESS && r != WDI_ERROR_NO_DEVICE) {
		say("listing the USB devices: %s", wdi_strerror(r));
		return finish(RC_FAILED, quiet, "Windows did not list the USB devices.");
	}
	for (d = list; d != NULL; d = d->next) {
		if (!is_rtl_receiver(d))
			continue;
		found++;
		say("dongle %04X:%04X interface %d, driver: %s", d->vid, d->pid, d->mi,
		    d->driver ? d->driver : "(none)");
		if (is_usable_driver(d->driver))
			usable++;
		else if (target == NULL)
			target = d;
	}

	if (!found)
		rc = finish(RC_NO_DONGLE, quiet, "No RTL-SDR dongle found. Plug it in and try again.");
	else if (target == NULL)
		rc = finish(RC_ALREADY, quiet, "The dongle already has its USB driver.");
	else if (list_only)
		rc = finish(RC_OK, quiet, "The dongle needs the WinUSB driver.");
	else if (!is_admin())
		rc = finish(RC_NOT_ADMIN, quiet, "Administrator rights are needed to install the driver.");
	else if (!quiet && MessageBoxA(NULL,
			"Install the WinUSB driver for the RTL-SDR dongle?\n\n"
			"This changes Windows: the driver is installed for this PC, and a self-signed "
			"certificate made on this PC is added to its trusted certificates. A TV program "
			"that used the dongle will not see it any more.",
			TITLE, MB_OKCANCEL | MB_ICONQUESTION | MB_DEFBUTTON2) != IDOK)
		rc = finish(RC_CANCELLED, 1, "Cancelled, nothing was changed.");
	else if (install(target) == RC_OK)
		rc = finish(RC_OK, quiet, "The driver is installed. Unplug the dongle and plug it in again.");
	else
		rc = finish(RC_FAILED, quiet, "The driver was not installed. Zadig (https://zadig.akeo.ie) "
					      "can be used instead.");
	if (list)
		wdi_destroy_list(list);
	return rc;
}
