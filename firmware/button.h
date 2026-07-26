/**
 * @file button.h
 * 按钮结构体定义与去抖处理接口。
 */
#ifndef BUTTON_H
#define BUTTON_H

#include <Arduino.h>
#include "config.h"

struct Button
{
	uint8_t pin;
	uint8_t keys[MAX_KEYS_PER_BUTTON];
	uint8_t keyCount;
	bool lastStableState;
	unsigned long lastDebounceTime;
};

extern Button buttons[BUTTON_COUNT];

void processButton(Button &btn);

#endif
