#ifndef CRYPTO_H
#define CRYPTO_H

#include <stddef.h>
#include "esp_err.h"

/*
 * Libsodium secretbox-baserad payload-kryptering.
 *
 * Wire-format: [24-byte nonce][N-byte ciphertext + 16-byte MAC]
 * Total overhead per meddelande = 40 bytes.
 *
 * Vi använder XChaCha20-Poly1305 (libsodium secretbox) som ger:
 *   - Konfidentialitet (XChaCha20-stream-cipher)
 *   - Integritet + autenticitet (Poly1305-MAC)
 *   - Skydd mot replay om nonce verifieras unikt på fog-sidan (TODO Fas B-2).
 */

#define CRYPTO_NONCE_LEN  24
#define CRYPTO_MAC_LEN    16
#define CRYPTO_OVERHEAD   (CRYPTO_NONCE_LEN + CRYPTO_MAC_LEN)

/*
 * Initierar Libsodium-state och laddar shared key från CRYPTO_KEY_HEX
 * i crypto_config.h. Måste anropas EN gång före första crypto_encrypt().
 */
esp_err_t crypto_init(void);

/*
 * Krypterar plain[0..plain_len-1] till out_buf.
 * out_buf måste vara minst plain_len + CRYPTO_OVERHEAD bytes.
 * Vid framgång sätts *out_len = plain_len + CRYPTO_OVERHEAD och 0 returneras.
 * Vid fel returneras -1.
 */
int crypto_encrypt(const unsigned char *plain, size_t plain_len,
                   unsigned char *out_buf, size_t *out_len);

#endif
