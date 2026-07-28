/**
 * @file keyboard.cpp
 * HID 键盘报告生成：维护最多 6 键 + 修饰键的活跃按键集，
 * 支持 add/remove/release 操作，自动区分修饰键与普通键。
 */
#include "keyboard.h"
#include "config.h"

Adafruit_USBD_HID usb_hid;

static uint8_t const desc_hid_report[] = {
	TUD_HID_REPORT_DESC_KEYBOARD()};

static uint8_t activeKeys[MAX_HID_KEYS] = {0};
static uint8_t activeKeyCount = 0;

void keyboardInit()
{
	usb_hid.setPollInterval(usb_hid_poll_interval);
	usb_hid.setReportDescriptor(desc_hid_report, sizeof(desc_hid_report));
	usb_hid.setStringDescriptor("RP2040 Keyboard");
	usb_hid.begin();

	while (!TinyUSBDevice.mounted())
		delay(1);
}

void addKey(uint8_t keycode)
{
	for (int i = 0; i < activeKeyCount; i++)
	{
		if (activeKeys[i] == keycode)
			return;
	}
	if (activeKeyCount < MAX_HID_KEYS)
	{
		activeKeys[activeKeyCount++] = keycode;
	}
}

void removeKey(uint8_t keycode)
{
	for (int i = 0; i < activeKeyCount; i++)
	{
		if (activeKeys[i] == keycode)
		{
			for (int j = i; j < activeKeyCount - 1; j++)
				activeKeys[j] = activeKeys[j + 1];
			activeKeyCount--;
			break;
		}
	}
}

void releaseAllKeys()
{
	activeKeyCount = 0;
	sendKeyboardReport();
}

void sendKeyboardReport()
{
	uint8_t modifiers = 0;
	uint8_t keycodes[MAX_HID_KEYS] = {0};
	uint8_t keyIdx = 0;

	for (int i = 0; i < activeKeyCount; i++)
	{
		uint8_t k = activeKeys[i];
		if (k >= HID_KEY_CONTROL_LEFT && k <= HID_KEY_GUI_RIGHT)
		{
			modifiers |= (1 << (k - HID_KEY_CONTROL_LEFT));
		}
		else if (keyIdx < MAX_HID_KEYS)
		{
			keycodes[keyIdx++] = k;
		}
	}

	usb_hid.keyboardReport(0, modifiers, keycodes);
}
