/* main.c - Sentrix Mark 2 wrist-hub firmware entry.
 *
 * Cooperative loop: pump USB, and at the field cadence latch + read all sensors,
 * frame the raw field, and stream it; emit genlock strobe edges as SYNC frames and
 * periodic HEALTH frames. (Production split: core1 = USB + housekeeping, core0 =
 * acquisition; see FIRMWARE.md. Single-core here keeps bring-up simple.) */
#include <stdint.h>
#include "pico/stdlib.h"
#include "hardware/i2c.h"
#include "config.h"
#include "acquire.h"
#include "usb.h"
#include "strobe.h"
#include "health.h"
#include "wire.h"

#define I2C_BAUD 1000000   /* 1 MHz fast-mode-plus; PIO I3C for the full array */
#define PKT_CAP  2048

static void buses_init(void) {
    i2c_init(i2c0, I2C_BAUD);
    gpio_set_function(4, GPIO_FUNC_I2C); gpio_set_function(5, GPIO_FUNC_I2C);
    gpio_pull_up(4); gpio_pull_up(5);
    i2c_init(i2c1, I2C_BAUD);
    gpio_set_function(6, GPIO_FUNC_I2C); gpio_set_function(7, GPIO_FUNC_I2C);
    gpio_pull_up(6); gpio_pull_up(7);
}

int main(void) {
    stdio_init_all();
    const device_config_t *cfg = config_active();

    buses_init();
    usb_init();
    acquire_init(cfg);
    strobe_init(cfg->strobe_hz);
    health_init(cfg->n_mag);

    const uint64_t field_period_us = (uint64_t)(1e6f / cfg->odr_field_hz);
    const uint64_t health_period_us = 200000;   /* 5 Hz */
    uint64_t next_field = 0, next_health = 0, frame_id = 0;
    uint8_t pkt[PKT_CAP];

    while (true) {
        usb_task();
        uint64_t now = time_us_64();

        if (now >= next_field && usb_ready()) {
            size_t n = acquire_field(cfg, pkt, sizeof(pkt), now, frame_id++);
            if (n && usb_send(pkt, n) == 0) health_usb_overrun();
            next_field = now + field_period_us;

            uint64_t seq;
            if (strobe_tick(now, &seq)) {
                size_t sn = sentrix_build_sync(pkt, sizeof(pkt), now, seq, 0);
                if (sn) usb_send(pkt, sn);
            }
        }
        if (now >= next_health && usb_ready()) {
            size_t hn = health_build(pkt, sizeof(pkt), now, cfg->calib_version);
            if (hn) usb_send(pkt, hn);
            next_health = now + health_period_us;
        }
    }
}
