/**
 * @file led.h
 * WS2812 LED 控制接口，运行于 core1。
 * 正常模式：呼吸彩虹。设置模式：白色常亮。
 */
#ifndef LED_H
#define LED_H

#include <Arduino.h>
#include <Adafruit_NeoPixel.h>
#include "config.h"

extern Adafruit_NeoPixel pixels;

void ledInit();
void ledLoop();
void setConfigModeLED(bool enabled);

#endif
