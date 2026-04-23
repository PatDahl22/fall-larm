#ifndef SECURITY_H
#define SECURITY_H

#include <stdint.h>

#define SECRET_KEY_LENGTH   32
#define DEVICE_ID_LENGTH    16


void security_init(void);

void security_get_device_id(char *out_id);

void security_get_key(uint8_t *out_key);


#endif