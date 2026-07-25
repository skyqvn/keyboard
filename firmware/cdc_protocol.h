/**
 * @file cdc_protocol.h
 * CDC 协议层接口：模式切换、帧解析、超时保护。
 */
#ifndef CDC_PROTOCOL_H
#define CDC_PROTOCOL_H

#include <Arduino.h>
#include "config.h"

extern bool configMode;

void cdcInit();
void cdcTask();
unsigned long cdcLastActivity();

#endif