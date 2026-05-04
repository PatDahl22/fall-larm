#include "crypto.h"

#include <stdio.h>
#include <string.h>
#include "sodium.h"
#include "esp_log.h"

#include "crypto_config.h"

static const char *TAG = "CRYPTO";

#define KEY_LEN  crypto_secretbox_KEYBYTES   /* 32 */

static unsigned char shared_key[KEY_LEN];
static bool initialized = false;

/*
 * Konverterar en ren hex-sträng till bytes. Returnerar 0 vid framgång,
 * -1 om längden eller tecknen inte är giltigt hex.
 */
static int hex_to_bytes(const char *hex, unsigned char *out, size_t out_len) {
    if (strlen(hex) != out_len * 2) {
        return -1;
    }
    for (size_t i = 0; i < out_len; i++) {
        unsigned int byte = 0;
        if (sscanf(hex + i * 2, "%2x", &byte) != 1) {
            return -1;
        }
        out[i] = (unsigned char)byte;
    }
    return 0;
}

esp_err_t crypto_init(void) {
    if (sodium_init() < 0) {
        ESP_LOGE(TAG, "sodium_init() failade");
        return ESP_FAIL;
    }

    if (hex_to_bytes(CRYPTO_KEY_HEX, shared_key, KEY_LEN) != 0) {
        ESP_LOGE(TAG, "CRYPTO_KEY_HEX är inte 64 giltiga hex-tecken");
        return ESP_FAIL;
    }

    /* Sanity: vägra köra med default-nyckel (alla nollor) */
    bool all_zero = true;
    for (size_t i = 0; i < KEY_LEN; i++) {
        if (shared_key[i] != 0) { all_zero = false; break; }
    }
    if (all_zero) {
        ESP_LOGE(TAG, "CRYPTO_KEY_HEX är default (alla nollor) — generera en riktig nyckel!");
        return ESP_FAIL;
    }

    initialized = true;
    ESP_LOGI(TAG, "Libsodium initialiserad. Nyckel laddad (%d bytes).", KEY_LEN);
    return ESP_OK;
}

int crypto_encrypt(const unsigned char *plain, size_t plain_len,
                   unsigned char *out_buf, size_t *out_len) {
    if (!initialized) {
        ESP_LOGE(TAG, "crypto_encrypt anropad innan crypto_init");
        return -1;
    }

    /* Layout: [nonce][ciphertext+MAC] */
    unsigned char *nonce  = out_buf;
    unsigned char *cipher = out_buf + CRYPTO_NONCE_LEN;

    randombytes_buf(nonce, CRYPTO_NONCE_LEN);

    if (crypto_secretbox_easy(cipher, plain, plain_len, nonce, shared_key) != 0) {
        ESP_LOGE(TAG, "crypto_secretbox_easy failade");
        return -1;
    }

    *out_len = CRYPTO_NONCE_LEN + plain_len + CRYPTO_MAC_LEN;
    return 0;
}
