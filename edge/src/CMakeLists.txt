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
        "nvs_buffer.c"
        "crypto.c"
    INCLUDE_DIRS
        "."
    # Fas C-1: CA-certifikatet verifierar broker-identiteten vid TLS-handskakning.
    # ca.crt kopieras hit från fog/config/certs/ca.crt efter gen_certs.sh:
    #   cp fog/config/certs/ca.crt edge/src/ca.crt
    # ESP-IDF exponerar filen som: _binary_ca_crt_start / _binary_ca_crt_end
    #
    # Fas C-3: client.crt + client.key är enhetens identitet vid mTLS.
    # Kopieras från fog/config/certs/devices/esp32-c6-01/ efter gen_device_cert.sh:
    #   cp fog/config/certs/devices/esp32-c6-01/client.crt edge/src/client.crt
    #   cp fog/config/certs/devices/esp32-c6-01/client.key edge/src/client.key
    # Exponeras som: _binary_client_crt_start/end och _binary_client_key_start/end
    EMBED_TXTFILES
        "ca.crt"
        "client.crt"
        "client.key"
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
