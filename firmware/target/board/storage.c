#include "storage.h"
#include "st.h"
#include <string.h>

/* The first two pages of bank 2. A chip with 128 KB has a gap between its two banks of 64 KB, so bank 2 starts here in every size
   (RM0440 table 7). The program is in bank 1: it goes on and feeds the watchdog while a page is erased, which takes 22 to 24 ms. */
#define BANK_2 0x08040000u
#define PAGES 2u

/* Another number whenever Stored_t changes. */
#define LAYOUT 4u

typedef struct {
    uint32_t layout;
    uint32_t sequence; /* the higher one is newer */
    Stored_t stored;
    uint32_t unused; /* the flash takes 64 bits at a time */
    uint32_t checksum;
} Entry_t;

#define ENTRY_WORDS (sizeof(Entry_t) / sizeof(uint32_t))
_Static_assert(sizeof(Entry_t) % sizeof(uint64_t) == 0u, "add or remove the unused word");

typedef enum { PAGE_BLANK, PAGE_VALID, PAGE_BROKEN } PageState_t;

static volatile bool reading, readFailed;

static uint32_t addressOf(uint32_t page)
{
    return BANK_2 + page * FLASH_PAGE_SIZE;
}

/* CRC-32 of everything before the checksum. */
static uint32_t checksumOf(const Entry_t *entry)
{
    const uint8_t *bytes = (const uint8_t *)entry;
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < offsetof(Entry_t, checksum); i++) {
        crc ^= bytes[i];
        for (uint32_t bit = 0; bit < 8u; bit++) {
            crc = (crc >> 1) ^ ((crc & 1u) != 0u ? 0xEDB88320u : 0u);
        }
    }
    return ~crc;
}

/* A supply that failed while the flash was written leaves words that raise the NMI when they are read. */
static PageState_t readPage(uint32_t page, Entry_t *entry)
{
    const volatile uint32_t *flash = (const volatile uint32_t *)addressOf(page);
    uint32_t words[ENTRY_WORDS];
    bool blank = true;

    readFailed = false;
    reading = true;
    for (uint32_t i = 0; i < ENTRY_WORDS; i++) {
        words[i] = flash[i];
        blank = blank && words[i] == 0xFFFFFFFFu;
    }
    __DSB();
    __ISB();
    reading = false;

    memcpy(entry, words, sizeof *entry);
    if (!readFailed && entry->layout == LAYOUT && entry->checksum == checksumOf(entry)) {
        return PAGE_VALID;
    }
    return blank && !readFailed ? PAGE_BLANK : PAGE_BROKEN;
}

/* Changes newest and its page only with STORAGE_LOADED. */
static StorageResult_t findNewest(Entry_t *newest, uint32_t *newestPage)
{
    StorageResult_t result = STORAGE_EMPTY;
    for (uint32_t page = 0; page < PAGES; page++) {
        Entry_t entry;
        const PageState_t state = readPage(page, &entry);
        if (state == PAGE_VALID && (result != STORAGE_LOADED || (int32_t)(entry.sequence - newest->sequence) > 0)) {
            *newest = entry;
            *newestPage = page;
            result = STORAGE_LOADED;
        } else if (state == PAGE_BROKEN && result == STORAGE_EMPTY) {
            result = STORAGE_BROKEN;
        }
    }
    return result;
}

static bool erase(uint32_t page)
{
    FLASH_EraseInitTypeDef erased = {.TypeErase = FLASH_TYPEERASE_PAGES, .Banks = FLASH_BANK_2, .Page = page, .NbPages = 1u};
    uint32_t failedPage;
    return HAL_FLASHEx_Erase(&erased, &failedPage) == HAL_OK;
}

static bool write(uint32_t page, const Entry_t *entry)
{
    uint64_t doubleWords[sizeof *entry / sizeof(uint64_t)];
    memcpy(doubleWords, entry, sizeof *entry);
    for (uint32_t i = 0; i < sizeof doubleWords / sizeof doubleWords[0]; i++) {
        if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_DOUBLEWORD, addressOf(page) + i * sizeof(uint64_t), doubleWords[i]) != HAL_OK) {
            return false;
        }
    }
    Entry_t written;
    return readPage(page, &written) == PAGE_VALID && memcmp(&written, entry, sizeof written) == 0;
}

/* Chips are delivered with two banks. An option bit joins them, and then these pages do not exist. */
static bool hasTwoBanks(void)
{
    return (FLASH->OPTR & FLASH_OPTR_DBANK) != 0u;
}

StorageResult_t STORAGE_Load(Stored_t *stored)
{
    Entry_t entry;
    uint32_t page;
    const StorageResult_t result = hasTwoBanks() ? findNewest(&entry, &page) : STORAGE_BROKEN;
    if (result == STORAGE_LOADED) {
        *stored = entry.stored;
    }
    return result;
}

bool STORAGE_Save(const Stored_t *stored)
{
    if (!hasTwoBanks()) {
        return false;
    }
    Entry_t entry = {0};
    uint32_t oldPage = 1u;
    const bool loaded = findNewest(&entry, &oldPage) == STORAGE_LOADED;
    const uint32_t newPage = 1u - oldPage;

    /* The flash only lasts for 10,000 erases. An older entry in the other page has to go, so then it saves anyway. */
    Entry_t other;
    if (loaded && memcmp(&entry.stored, stored, sizeof *stored) == 0 && readPage(newPage, &other) == PAGE_BLANK) {
        return true;
    }

    entry.layout = LAYOUT;
    entry.sequence++;
    entry.stored = *stored;
    entry.checksum = checksumOf(&entry);

    HAL_FLASH_Unlock();
    __HAL_FLASH_CLEAR_FLAG(FLASH_FLAG_SR_ERRORS); /* an old error would refuse the first command */
    const bool saved = erase(newPage) && write(newPage, &entry);
    if (saved) {
        /* So an older entry only ever comes back when the supply failed while saving, never because the newer one went bad. */
        erase(oldPage);
    }
    HAL_FLASH_Lock();
    return saved;
}

bool STORAGE_CausedNmi(void)
{
    if (!reading) {
        return false;
    }
    /* The address in ECCR may be wrong after a reset during a write (ES0430 2.2.3), so it is not checked. */
    FLASH->ECCR |= FLASH_ECCR_ECCD;
    readFailed = true;
    return true;
}
