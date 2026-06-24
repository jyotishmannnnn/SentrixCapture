/* usb_descriptors.c — TinyUSB device/config/string descriptors for the Sentrix
 * Mark 2 wrist hub (RP2350A). CAPFW-0: completes the enumeration path so the
 * board appears as a vendor-class device with one bulk-IN frame pipe (0x81), one
 * bulk-OUT config pipe (0x01), and the EP0 control endpoint (GET_INFO et al. are
 * served in usb.c). No sensor / I3C / protocol work here.
 *
 * Endpoints + class match docs/USB_PROTOCOL.md exactly.
 */
#include <string.h>

#include "tusb.h"

/* ---------------------------------------------------------------------------
 * Vendor ID / Product ID
 *
 * DEVELOPMENT PLACEHOLDERS. 0xCAFE is the TinyUSB example VID and MUST NOT ship
 * on real product. Before any external release, allocate a real PID — e.g. via
 * https://pid.codes (open-source USB VID 0x1209) — and update both values plus
 * the host-side discovery filter (SentrixCapture discovery.py / pyusb backend).
 * ------------------------------------------------------------------------- */
#define SENTRIX_USB_VID   0xCAFE
#define SENTRIX_USB_PID   0x4001
#define SENTRIX_USB_BCD   0x0100   /* device release 1.00 */

/* String descriptor indices. */
enum {
    STRID_LANGID = 0,
    STRID_MANUFACTURER,
    STRID_PRODUCT,
    STRID_SERIAL,
};

/* Endpoint addresses (see docs/USB_PROTOCOL.md). */
#define EPNUM_VENDOR_OUT  0x01
#define EPNUM_VENDOR_IN   0x81

/* ===========================================================================
 * Device descriptor
 * ========================================================================= */
static const tusb_desc_device_t desc_device = {
    .bLength            = sizeof(tusb_desc_device_t),
    .bDescriptorType    = TUSB_DESC_DEVICE,
    .bcdUSB             = 0x0200,            /* USB 2.0 (Full Speed) */

    /* Class defined at the interface (vendor-specific), not the device. */
    .bDeviceClass       = 0x00,
    .bDeviceSubClass    = 0x00,
    .bDeviceProtocol    = 0x00,

    .bMaxPacketSize0    = CFG_TUD_ENDPOINT0_SIZE,

    .idVendor           = SENTRIX_USB_VID,
    .idProduct          = SENTRIX_USB_PID,
    .bcdDevice          = SENTRIX_USB_BCD,

    .iManufacturer      = STRID_MANUFACTURER,
    .iProduct           = STRID_PRODUCT,
    .iSerialNumber      = STRID_SERIAL,

    .bNumConfigurations = 0x01,
};

/* Invoked on GET DEVICE DESCRIPTOR. */
const uint8_t *tud_descriptor_device_cb(void) {
    return (const uint8_t *) &desc_device;
}

/* ===========================================================================
 * Configuration descriptor: 1 vendor interface, 2 bulk endpoints
 * ========================================================================= */
enum {
    ITF_NUM_VENDOR = 0,
    ITF_NUM_TOTAL,
};

#define CONFIG_TOTAL_LEN  (TUD_CONFIG_DESC_LEN + TUD_VENDOR_DESC_LEN)

static const uint8_t desc_configuration[] = {
    /* config: number, interface count, string index, total length, attributes, power (mA) */
    TUD_CONFIG_DESCRIPTOR(1, ITF_NUM_TOTAL, 0, CONFIG_TOTAL_LEN,
                          TUSB_DESC_CONFIG_ATT_REMOTE_WAKEUP, 100),

    /* vendor interface: itf number, string index, EP OUT, EP IN, EP size */
    TUD_VENDOR_DESCRIPTOR(ITF_NUM_VENDOR, 0, EPNUM_VENDOR_OUT, EPNUM_VENDOR_IN, 64),
};

/* Invoked on GET CONFIGURATION DESCRIPTOR. Single configuration → index ignored. */
const uint8_t *tud_descriptor_configuration_cb(uint8_t index) {
    (void) index;
    return desc_configuration;
}

/* ===========================================================================
 * String descriptors
 * ========================================================================= */
static const char *string_desc_arr[] = {
    (const char[]){0x09, 0x04},      /* 0: supported language = English (0x0409) */
    "Sentrix Robotics",              /* 1: Manufacturer */
    "Sentrix Mark2 Glove",           /* 2: Product */
    "SENTRIX-0001",                  /* 3: Serial (TODO: chip UID via pico_unique_id) */
};

static uint16_t _desc_str[32];       /* 1 length/type word + up to 31 UTF-16 chars */

/* Invoked on GET STRING DESCRIPTOR. Converts ASCII → UTF-16LE. */
const uint16_t *tud_descriptor_string_cb(uint8_t index, uint16_t langid) {
    (void) langid;
    uint8_t chr_count;

    if (index == STRID_LANGID) {
        memcpy(&_desc_str[1], string_desc_arr[STRID_LANGID], 2);
        chr_count = 1;
    } else {
        if (index >= sizeof(string_desc_arr) / sizeof(string_desc_arr[0])) {
            return NULL;   /* unknown index → STALL */
        }
        const char *str = string_desc_arr[index];
        chr_count = (uint8_t) strlen(str);
        const uint8_t max_count = sizeof(_desc_str) / sizeof(_desc_str[0]) - 1;
        if (chr_count > max_count) chr_count = max_count;
        for (uint8_t i = 0; i < chr_count; i++) {
            _desc_str[1 + i] = str[i];
        }
    }

    /* first word = (type << 8) | total byte length */
    _desc_str[0] = (uint16_t) ((TUSB_DESC_STRING << 8) | (2 * chr_count + 2));
    return _desc_str;
}
