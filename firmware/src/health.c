/* health.c - device status. Feeds host QA + SentrixSync 'source' confidence. */
#include "health.h"
#include "wire.h"
#include "sentrix_frame.h"
#include <string.h>
#include "pico/time.h"

#define MAX_BUSES 8
static uint16_t s_n_buses = 0;
static uint32_t s_bus_errors[MAX_BUSES];
static uint32_t s_usb_overruns = 0;
static int16_t  s_die_temp_x100 = 0;

void health_init(uint16_t n_buses) {
    s_n_buses = n_buses > MAX_BUSES ? MAX_BUSES : n_buses;
    memset(s_bus_errors, 0, sizeof(s_bus_errors));
    s_usb_overruns = 0;
}
void health_bus_error(uint16_t bus) { if (bus < s_n_buses) s_bus_errors[bus]++; }
void health_usb_overrun(void) { s_usb_overruns++; }
void health_set_die_temp(float c) { s_die_temp_x100 = (int16_t)(c * 100.0f); }

size_t health_build(uint8_t *out, size_t out_cap, uint64_t now_us, uint32_t calib_version) {
    uint8_t payload[sizeof(sentrix_health_frame_hdr_t) + MAX_BUSES * 4 + 4];
    sentrix_health_frame_hdr_t h;
    memset(&h, 0, sizeof(h));
    h.hdr.frame_type = SENTRIX_FRAME_HEALTH;
    h.hdr.schema_version = SENTRIX_FRAME_SCHEMA_VERSION;
    h.hdr.calib_version = calib_version;
    h.hdr.t_capture_us = now_us;
    h.die_temp_c_x100 = s_die_temp_x100;
    h.supply_mv = 3300;
    h.usb_overruns = s_usb_overruns;
    h.uptime_us = now_us;
    h.n_buses = s_n_buses;
    memcpy(payload, &h, sizeof(h));
    memcpy(payload + sizeof(h), s_bus_errors, (size_t)s_n_buses * 4);
    size_t plen = sizeof(h) + (size_t)s_n_buses * 4;   /* dropout bitmap omitted (0 sensors flagged) */
    return sentrix_frame_packet(out, payload, (uint16_t)plen);
}
