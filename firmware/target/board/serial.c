#include "serial.h"
#include "st.h"
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wconversion"
#pragma GCC diagnostic ignored "-Wsign-conversion"
#include "tusb.h"
#pragma GCC diagnostic pop
#include <string.h>

/* The control interrupt has 0 and must be able to interrupt this one. */
#define USB_PRIORITY 8u
#define HSI48_PATIENCE_ms 2u

/* shortcut: the pid.codes number for tests at home. The project needs its own before anyone else gets a board. */
#define VENDOR_ID 0x1209u
#define PRODUCT_ID 0x0001u

enum { INTERFACE_CDC, INTERFACE_CDC_DATA, INTERFACES };
enum { STRING_LANGUAGE, STRING_MANUFACTURER, STRING_PRODUCT, STRING_SERIAL };
#define ENDPOINT_NOTIFY 0x81
#define ENDPOINT_OUT 0x02
#define ENDPOINT_IN 0x82
#define CONFIGURATION_SIZE (TUD_CONFIG_DESC_LEN + TUD_CDC_DESC_LEN)

uint8_t const *tud_descriptor_device_cb(void)
{
    static const tusb_desc_device_t device = {
        .bLength = sizeof(tusb_desc_device_t),
        .bDescriptorType = TUSB_DESC_DEVICE,
        .bcdUSB = 0x0200,
        .bDeviceClass = TUSB_CLASS_MISC,
        .bDeviceSubClass = MISC_SUBCLASS_COMMON,
        .bDeviceProtocol = MISC_PROTOCOL_IAD,
        .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
        .idVendor = VENDOR_ID,
        .idProduct = PRODUCT_ID,
        .bcdDevice = 0x0140,
        .iManufacturer = STRING_MANUFACTURER,
        .iProduct = STRING_PRODUCT,
        .iSerialNumber = STRING_SERIAL,
        .bNumConfigurations = 1,
    };
    return (uint8_t const *)&device;
}

uint8_t const *tud_descriptor_configuration_cb(uint8_t index)
{
    (void)index;
    static const uint8_t configuration[] = {
        TUD_CONFIG_DESCRIPTOR(1, INTERFACES, 0, CONFIGURATION_SIZE, 0, 100),
        TUD_CDC_DESCRIPTOR(INTERFACE_CDC, 0, ENDPOINT_NOTIFY, 8, ENDPOINT_OUT, ENDPOINT_IN, 64),
    };
    return configuration;
}

/* The number of the chip, so that a PC gives the same board the same port again. */
static const char *serialNumber(void)
{
    static char number[25];
    const uint32_t words[] = {HAL_GetUIDw0(), HAL_GetUIDw1(), HAL_GetUIDw2()};
    for (uint32_t i = 0; i < 24u; i++) {
        number[i] = "0123456789ABCDEF"[words[i / 8u] >> (28u - 4u * (i % 8u)) & 0xFu];
    }
    return number;
}

uint16_t const *tud_descriptor_string_cb(uint8_t index, uint16_t language)
{
    (void)language;
    static uint16_t descriptor[32]; /* length and type, then UTF-16 */
    uint16_t length = 0;

    if (index == STRING_LANGUAGE) {
        descriptor[1] = 0x0409; /* English */
        length = 1;
    } else {
        const char *text = index == STRING_MANUFACTURER ? "openMPPT"
                           : index == STRING_PRODUCT    ? "openMPPT v1.4"
                           : index == STRING_SERIAL     ? serialNumber()
                                                        : NULL;
        if (text == NULL) {
            return NULL;
        }
        for (; text[length] != '\0' && length < 31u; length++) {
            descriptor[1u + length] = (uint8_t)text[length];
        }
    }
    descriptor[0] = (uint16_t)(TUSB_DESC_STRING << 8 | (2u * length + 2u));
    return descriptor;
}

void USB_LP_IRQHandler(void)
{
    tud_int_handler(0);
}

/* USB needs 48 MHz within 0.25 %. The internal oscillator gets there by following the 1 ms beat of the PC (CRS). */
void SERIAL_Init(void)
{
    RCC->CRRCR |= RCC_CRRCR_HSI48ON;
    const uint32_t start_ms = HAL_GetTick();
    while ((RCC->CRRCR & RCC_CRRCR_HSI48RDY) == 0u) {
        if (HAL_GetTick() - start_ms > HSI48_PATIENCE_ms) {
            return; /* no USB then, the converter stays off */
        }
    }
    __HAL_RCC_CRS_CLK_ENABLE();
    __HAL_RCC_USB_CLK_ENABLE();
    CRS->CR |= CRS_CR_AUTOTRIMEN | CRS_CR_CEN; /* follows USB after reset */

    NVIC_SetPriority(USB_LP_IRQn, USB_PRIORITY);
    const tusb_rhport_init_t device = {.role = TUSB_ROLE_DEVICE, .speed = TUSB_SPEED_AUTO};
    tusb_init(0, &device);
}

void SERIAL_Poll(void)
{
    tud_task();
}

int SERIAL_Read(void)
{
    return (int)tud_cdc_read_char();
}

void SERIAL_Write(const char *text)
{
    const uint32_t length = (uint32_t)strlen(text);
    if (tud_cdc_connected() && tud_cdc_write_available() >= length) {
        tud_cdc_write(text, length);
        tud_cdc_write_flush();
    }
}
