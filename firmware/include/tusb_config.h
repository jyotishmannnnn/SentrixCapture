/* tusb_config.h — TinyUSB device configuration for the Sentrix Mark 2 wrist hub
 * (RP2350A, USB Full-Speed, vendor class). CAPFW-0: makes the firmware link +
 * enumerate. No protocol redesign — matches docs/USB_PROTOCOL.md (vendor class,
 * bulk IN 0x81 + bulk OUT 0x01 + EP0 control).
 *
 * MCU and OS are supplied by the Pico SDK's TinyUSB integration; we only guard
 * with safe defaults so the header is self-contained for static review.
 */
#ifndef _TUSB_CONFIG_H_
#define _TUSB_CONFIG_H_

#ifdef __cplusplus
extern "C" {
#endif

/* ---------- board / MCU ---------- */
/* The Pico SDK sets CFG_TUSB_MCU (rp2040-family port, covers RP2350) and
 * CFG_TUSB_OS = OPT_OS_PICO via the build. Guarded defaults for standalone lint. */
#ifndef CFG_TUSB_MCU
#define CFG_TUSB_MCU          OPT_MCU_RP2040
#endif

#ifndef CFG_TUSB_OS
#define CFG_TUSB_OS           OPT_OS_PICO
#endif

#ifndef CFG_TUSB_DEBUG
#define CFG_TUSB_DEBUG        0
#endif

/* Device mode, full speed, RHPort 0. */
#define CFG_TUSB_RHPORT0_MODE (OPT_MODE_DEVICE | OPT_MODE_FULL_SPEED)

#ifndef CFG_TUSB_MEM_SECTION
#define CFG_TUSB_MEM_SECTION
#endif
#ifndef CFG_TUSB_MEM_ALIGN
#define CFG_TUSB_MEM_ALIGN    __attribute__((aligned(4)))
#endif

/* ---------- device stack ---------- */
#define CFG_TUD_ENABLED       1
#define CFG_TUD_ENDPOINT0_SIZE 64

/* ---------- classes: vendor only ---------- */
#define CFG_TUD_CDC           0
#define CFG_TUD_MSC           0
#define CFG_TUD_HID           0
#define CFG_TUD_MIDI          0
#define CFG_TUD_VENDOR        1

/* Vendor bulk FIFOs. TX is generous so the field/health stream is not starved at
 * USB FS (~1.2 MB/s usable; budget in docs/USB_PROTOCOL.md). RX is small (only
 * config blobs ever arrive on the OUT pipe). */
#define CFG_TUD_VENDOR_RX_BUFSIZE  256
#define CFG_TUD_VENDOR_TX_BUFSIZE  2048

#ifdef __cplusplus
}
#endif

#endif /* _TUSB_CONFIG_H_ */
