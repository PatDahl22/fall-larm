# Komponenten "main" som ESP-IDF förväntar sig som applikationens entry point.
# Lägger till alla våra .c-filer som källor och pekar ut katalogen som
# include-path så att modulerna kan #include varandras headers.
#
# Krav på components: nvs_flash + esp_wifi + esp_event + esp_netif behövs
# för WiFi-stacken. esp-mqtt-paketet ligger redan i ESP-IDF-base. esp-sntp
# kommer via lwip. Inga extra REQUIRES behövs i regel — IDF resolver dem
# automatiskt — men vi listar dem explicit för tydlighetens skull.

idf_component_register(
    SRCS
        "main.c"
        "accelerometer.c"
        "led.c"
        "buzzer.c"
        "button.c"
        "device_id.c"
        "wifi.c"
        "timesync.c"
        "mqtt.c"
        "publisher.c"
        "crypto.c"
    INCLUDE_DIRS
        "."
    # Fas C-1: Bädda in CA-certifikatet som en C-array i firmware-imagen.
    # ca.crt kopieras hit från fog/config/certs/ca.crt efter gen_certs.sh.
    # ESP-IDF exponerar filen som: _binary_ca_crt_start / _binary_ca_crt_end
    #
    # Fas C-3: Lägg till client.crt och client.key nedan för mTLS:
    #   "client.crt"
    #   "client.key"
    EMBED_FILES
        "ca.crt"
    REQUIRES
        nvs_flash
        esp_wifi
        esp_event
        esp_netif
        esp_timer
        esp_hw_support
        driver
        mqtt
        lwip
        freertos
        libsodium
        esp-tls
)
