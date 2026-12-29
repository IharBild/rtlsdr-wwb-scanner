#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include "airspy.h"

extern int model_in_flight_at_switch, model_switches, model_raw_io;
static volatile int blocks;

static int count(airspy_transfer_t *t) { (void)t; blocks++; return 0; }

#define CHECK(x) do { if (!(x)) { printf("FAIL line %d: %s\n", __LINE__, #x); exit(1); } } while (0)

static void stream(struct airspy_device *d)
{
	int i;
	blocks = 0;
	CHECK(airspy_start_rx(d, count, NULL) == AIRSPY_SUCCESS);
	for (i = 0; i < 2000 && blocks < 40; i++)
		usleep(1000);
	CHECK(blocks >= 40);
	CHECK(airspy_is_streaming(d) == AIRSPY_TRUE);
	CHECK(airspy_stop_rx(d) == AIRSPY_SUCCESS);
}

int main(void)
{
	struct airspy_device *d;
	setenv("WWB_AIRSPY_RAW_IO", "0", 1);
	CHECK(airspy_open_sn(&d, 0x637862DC2E83B8D7ULL) == AIRSPY_SUCCESS);
	CHECK(airspy_set_sample_type(d, AIRSPY_SAMPLE_FLOAT32_IQ) == AIRSPY_SUCCESS);
	CHECK(airspy_set_samplerate(d, 6000000) == AIRSPY_SUCCESS);
	stream(d);
	CHECK(model_switches == 0 && airspy_wwb_raw_io(d) == 0);
	printf("OK off: the endpoint is not touched\n");
	setenv("WWB_AIRSPY_RAW_IO", "1", 1);
	stream(d);
	CHECK(model_switches == 1 && model_raw_io == 1 && airspy_wwb_raw_io(d) == 1);
	CHECK(model_in_flight_at_switch == 0);
	printf("OK on: switched once, nothing in flight\n");
	stream(d);
	CHECK(model_switches == 1 && airspy_wwb_raw_io(d) == 1);
	printf("OK restart: stays on\n");
	setenv("WWB_AIRSPY_RAW_IO", "0", 1);
	stream(d);
	CHECK(model_switches == 2 && model_raw_io == 0 && airspy_wwb_raw_io(d) == 0);
	printf("OK off again\n");
	CHECK(airspy_close(d) == AIRSPY_SUCCESS);
	printf("OK close\n");
	return 0;
}
