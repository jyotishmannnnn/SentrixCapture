/* usb.h - TinyUSB vendor transport (bulk-IN frame stream + control endpoint). */
#ifndef SENTRIX_USB_H
#define SENTRIX_USB_H
#include <stddef.h>
#include <stdint.h>

void usb_init(void);
void usb_task(void);                       /* pump TinyUSB; call from core1 loop */
/* Enqueue a framed packet to the bulk-IN stream. Returns bytes accepted (0 if the
 * FIFO is full -> caller increments usb_overruns in health). */
size_t usb_send(const uint8_t *packet, size_t len);
int    usb_ready(void);                    /* host has opened the bulk endpoint */

#endif
