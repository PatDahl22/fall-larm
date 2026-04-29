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
)
