#include <Adafruit_NeoPixel.h>
#include <Adafruit_TinyUSB.h>

#if !defined(ARDUINO_ARCH_RP2040)
#error "This sketch requires RP2040 series boards."
#endif

#include "config.h"
#include "button.h"
#include "keyboard.h"
#include "led.h"
#include "cdc_protocol.h"
#include "config_store.h"

int usb_hid_poll_interval = 1;
uint8_t debounceDelayMs = DEBOUNCE_DELAY_MS;

void setup()
{
	for (int i = 0; i < BUTTON_COUNT; i++)
		pinMode(buttons[i].pin, INPUT_PULLUP);

	loadConfigFromFlash();
	keyboardInit();
	cdcInit();
}

void loop()
{
	cdcTask();

	if (!configMode)
	{
		for (int i = 0; i < BUTTON_COUNT; i++)
			processButton(buttons[i]);
	}
}

void setup1()
{
	ledInit();
}

void loop1()
{
	ledLoop();
}
