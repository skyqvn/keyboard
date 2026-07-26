/**
 * @file button.cpp
 * 按钮去抖与状态变化处理，变化时调用 keyboard 模块更新 HID 报告。
 */
#include "button.h"
#include "keyboard.h"

Button buttons[BUTTON_COUNT] = {
	{BTN0_PIN, {HID_KEY_ARROW_LEFT}, 1, HIGH, 0},
	{BTN1_PIN, {HID_KEY_ARROW_DOWN}, 1, HIGH, 0},
	{BTN2_PIN, {HID_KEY_ARROW_UP}, 1, HIGH, 0},
	{BTN3_PIN, {HID_KEY_ARROW_RIGHT}, 1, HIGH, 0},
};

void processButton(Button &btn)
{
	bool currentReading = digitalRead(btn.pin);

	if (currentReading != btn.lastStableState &&
		(millis() - btn.lastDebounceTime) > debounceDelayMs)
	{
		btn.lastStableState = currentReading;
		btn.lastDebounceTime = millis();

		if (btn.lastStableState == LOW)
		{
			for (int i = 0; i < btn.keyCount; i++)
				addKey(btn.keys[i]);
		}
		else
		{
			for (int i = 0; i < btn.keyCount; i++)
				removeKey(btn.keys[i]);
		}
		sendKeyboardReport();
	}
}
