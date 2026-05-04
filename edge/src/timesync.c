#include "timesync.h"

#include <time.h>
#include "esp_log.h"
#include "esp_sntp.h"

static const char *TAG = "TIMESYNC";

static void on_time_synced(struct timeval *tv) {
    time_t now = tv->tv_sec;
    struct tm tm_utc;
    gmtime_r(&now, &tm_utc);
    char buf[32];
    strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &tm_utc);
    ESP_LOGI(TAG, "Tid synkad: %s", buf);
}

void timesync_init(void) {
    ESP_LOGI(TAG, "Startar SNTP mot pool.ntp.org");
    esp_sntp_setoperatingmode(SNTP_OPMODE_POLL);
    esp_sntp_setservername(0, "pool.ntp.org");
    sntp_set_time_sync_notification_cb(on_time_synced);
    esp_sntp_init();
}
