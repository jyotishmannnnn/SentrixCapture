/* strobe.c - genlock strobe. A PIO program drives the physical pulse train on real
 * hardware (deterministic edges); here we model the cadence + edge timestamps that
 * become SYNC frames. The PIO .pio program is a bring-up TODO. */
#include "strobe.h"
#include "hardware/gpio.h"

#define STROBE_GPIO 15

static uint64_t s_period_us = 10000;   /* default 100 Hz */
static uint64_t s_next_us = 0;
static uint64_t s_seq = 0;
static int      s_level = 0;

void strobe_init(float hz) {
    gpio_init(STROBE_GPIO);
    gpio_set_dir(STROBE_GPIO, GPIO_OUT);
    if (hz > 0.0f) s_period_us = (uint64_t)(1e6f / hz);
    s_next_us = 0;
}

int strobe_tick(uint64_t now_us, uint64_t *seq) {
    if (now_us < s_next_us) return 0;
    s_level ^= 1;
    gpio_put(STROBE_GPIO, s_level);
    s_next_us = now_us + s_period_us;
    if (seq) *seq = s_seq;
    s_seq++;
    return 1;
}
