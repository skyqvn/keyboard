/**
 * @file config_store.h
 * Flash 持久化配置读写接口。
 * loadConfigFromFlash 在 setup() 中调用，覆盖固件默认值；
 * saveConfigToFlash 在每次 CONFIG_SET 成功后调用。
 */
#ifndef CONFIG_STORE_H
#define CONFIG_STORE_H

#include <Arduino.h>
#include "config.h"

bool loadConfigFromFlash();
void saveConfigToFlash();

#endif
