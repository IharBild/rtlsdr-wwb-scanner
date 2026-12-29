/* A libusb model for airspy.c on Linux: one Airspy, bulk transfers completed
 * by handle_events. It records when RAW_IO is switched against what is in
 * flight. Used by run_model.sh; no hardware. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <pthread.h>
#include <libusb.h>

#define QMAX 64
static struct libusb_transfer *queue[QMAX];
static int cancelled[QMAX];
static int queued;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
int model_in_flight_at_switch;	/* transfers queued when RAW_IO was set */
int model_switches;
int model_raw_io;
int model_receiver_mode;
static int fake;

int libusb_init(libusb_context **ctx) { *ctx = (libusb_context *)&fake; return 0; }
void libusb_exit(libusb_context *ctx) { (void)ctx; }
int libusb_set_option(libusb_context *ctx, enum libusb_option option, ...) { (void)ctx; (void)option; return 0; }
ssize_t libusb_get_device_list(libusb_context *ctx, libusb_device ***list)
{
	static libusb_device *devs[2];
	(void)ctx;
	devs[0] = (libusb_device *)&fake;
	devs[1] = NULL;
	*list = devs;
	return 1;
}
void libusb_free_device_list(libusb_device **list, int unref) { (void)list; (void)unref; }
int libusb_get_device_descriptor(libusb_device *dev, struct libusb_device_descriptor *d)
{
	(void)dev;
	memset(d, 0, sizeof(*d));
	d->idVendor = 0x1d50;
	d->idProduct = 0x60a1;
	d->iSerialNumber = 3;
	return 0;
}
int libusb_open(libusb_device *dev, libusb_device_handle **h) { (void)dev; *h = (libusb_device_handle *)&fake; return 0; }
void libusb_close(libusb_device_handle *h) { (void)h; model_raw_io = 0; }
int libusb_get_string_descriptor_ascii(libusb_device_handle *h, uint8_t index, unsigned char *data, int length)
{
	(void)h; (void)index;
	snprintf((char *)data, length, "AIRSPY SN:637862DC2E83B8D7");
	return 26;
}
int libusb_set_configuration(libusb_device_handle *h, int c) { (void)h; (void)c; return 0; }
int libusb_claim_interface(libusb_device_handle *h, int i) { (void)h; (void)i; return 0; }
int libusb_release_interface(libusb_device_handle *h, int i) { (void)h; (void)i; return 0; }
int libusb_kernel_driver_active(libusb_device_handle *h, int i) { (void)h; (void)i; return 0; }
int libusb_detach_kernel_driver(libusb_device_handle *h, int i) { (void)h; (void)i; return 0; }
int libusb_wrap_sys_device(libusb_context *c, intptr_t fd, libusb_device_handle **h) { (void)c; (void)fd; (void)h; return -1; }
int libusb_clear_halt(libusb_device_handle *h, unsigned char ep) { (void)h; (void)ep; return 0; }

int libusb_control_transfer(libusb_device_handle *h, uint8_t type, uint8_t request, uint16_t value,
	uint16_t index, unsigned char *data, uint16_t length, unsigned int timeout)
{
	(void)h; (void)timeout;
	if (request == 1)		/* AIRSPY_RECEIVER_MODE */
		model_receiver_mode = value;
	if ((type & 0x80) && data) {
		memset(data, 0, length);
		if (request == 25) {	/* AIRSPY_GET_SAMPLERATES */
			uint32_t *out = (uint32_t *)data;
			if (index == 0) {
				out[0] = 2;
			} else {
				out[0] = 6000000;
				out[1] = 3000000;
			}
		} else if (length) {
			data[0] = 1;
		}
	}
	return length;
}

struct libusb_transfer *libusb_alloc_transfer(int iso) { (void)iso; return calloc(1, sizeof(struct libusb_transfer)); }
void libusb_free_transfer(struct libusb_transfer *t) { free(t); }
int libusb_submit_transfer(struct libusb_transfer *t)
{
	int i;
	pthread_mutex_lock(&lock);
	for (i = 0; i < queued; i++)
		if (queue[i] == t) {
			pthread_mutex_unlock(&lock);
			return LIBUSB_ERROR_BUSY;
		}
	cancelled[queued] = 0;
	queue[queued++] = t;
	pthread_mutex_unlock(&lock);
	return 0;
}
int libusb_cancel_transfer(struct libusb_transfer *t)
{
	int i, r = LIBUSB_ERROR_NOT_FOUND;
	pthread_mutex_lock(&lock);
	for (i = 0; i < queued; i++)
		if (queue[i] == t) {
			cancelled[i] = 1;
			r = 0;
		}
	pthread_mutex_unlock(&lock);
	return r;
}
static struct libusb_transfer *take(int *was_cancelled)
{
	struct libusb_transfer *t = NULL;
	pthread_mutex_lock(&lock);
	if (queued) {
		t = queue[0];
		*was_cancelled = cancelled[0];
		queued--;
		memmove(queue, queue + 1, queued * sizeof(queue[0]));
		memmove(cancelled, cancelled + 1, queued * sizeof(cancelled[0]));
	}
	pthread_mutex_unlock(&lock);
	return t;
}
int libusb_handle_events_timeout_completed(libusb_context *ctx, struct timeval *tv, int *completed)
{
	int was_cancelled = 0, n;
	struct libusb_transfer *t;
	(void)ctx; (void)completed;
	n = (tv->tv_sec || tv->tv_usec) ? 1 : QMAX;
	while (n-- > 0 && (t = take(&was_cancelled)) != NULL) {
		if (!was_cancelled)
			usleep(500);
		t->status = was_cancelled ? LIBUSB_TRANSFER_CANCELLED : LIBUSB_TRANSFER_COMPLETED;
		t->actual_length = was_cancelled ? 0 : t->length;
		t->callback(t);
	}
	return 0;
}
int libusb_get_max_raw_io_transfer_size(libusb_device_handle *h, uint8_t ep) { (void)h; (void)ep; return 2097152; }
int libusb_endpoint_set_raw_io(libusb_device_handle *h, uint8_t ep, int enable)
{
	(void)h; (void)ep;
	pthread_mutex_lock(&lock);
	model_in_flight_at_switch += queued;
	pthread_mutex_unlock(&lock);
	model_switches++;
	model_raw_io = enable;
	return 0;
}
