/**
 * @file keyboard.h
 * USB HID 键盘报告管理接口。
 * 维护活跃按键集，支持组合键（含修饰键），发送标准键盘报告。
 */
#ifndef KEYBOARD_H
#define KEYBOARD_H

#include <Arduino.h>
#include <Adafruit_TinyUSB.h>
#include "config.h"

extern Adafruit_USBD_HID usb_hid;

void keyboardInit();
void addKey(uint8_t keycode);
void removeKey(uint8_t keycode);
void releaseAllKeys();
void sendKeyboardReport();

#endif
