/* strobe.h - camera genlock pulse generation + edge timestamping. */
#ifndef SENTRIX_STROBE_H
#define SENTRIX_STROBE_H
#include <stdint.h>

void     strobe_init(float hz);
/* Emit a strobe edge if one is due at `now_us`; returns 1 and fills *seq when an
 * edge was emitted (caller sends a SYNC frame timestamped at now_us). */
int      strobe_tick(uint64_t now_us, uint64_t *seq);

#endif
