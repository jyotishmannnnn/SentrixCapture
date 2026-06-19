/* usb.c - TinyUSB vendor-class transport. Bulk-IN carries the framed wire stream;
 * the control endpoint serves GET_INFO/GET_DESCRIPTOR/SET_CONFIG/START/STOP
 * (docs/USB_PROTOCOL.md). Descriptor tables live in usb_descriptors.c (Pico/TinyUSB
 * boilerplate, omitted here). */
#include "usb.h"
#include "config.h"
#include "tusb.h"

void usb_init(void) { tusb_init(); }
void usb_task(void) { tud_task(); }
int  usb_ready(void) { return tud_vendor_mounted(); }

size_t usb_send(const uint8_t *packet, size_t len) {
    if (!tud_vendor_mounted()) return 0;
    if (tud_vendor_write_available() < len) return 0;   /* FIFO full -> overrun */
    size_t n = tud_vendor_write(packet, (uint32_t)len);
    tud_vendor_write_flush();
    return n;
}

/* Vendor control requests (bRequest per USB_PROTOCOL.md). Minimal GET_INFO. */
bool tud_vendor_control_xfer_cb(uint8_t rhport, uint8_t stage,
                                tusb_control_request_t const *req) {
    if (stage != CONTROL_STAGE_SETUP) return true;
    const device_config_t *cfg = config_active();
    switch (req->bRequest) {
        case 0x01: {  /* GET_INFO */
            uint8_t info[8];
            info[0] = 0; info[1] = 1;                       /* fw_version major.minor */
            info[2] = (uint8_t)(cfg->descriptor_version & 0xFF);
            info[3] = (uint8_t)(cfg->descriptor_version >> 8);
            info[4] = (uint8_t)(cfg->calib_version & 0xFF);
            info[5] = (uint8_t)(cfg->n_mag & 0xFF);
            info[6] = (uint8_t)(cfg->n_dyn & 0xFF);
            info[7] = 0;
            return tud_control_xfer(rhport, req, info, sizeof(info));
        }
        default:
            return false;  /* STALL unknown requests */
    }
}
