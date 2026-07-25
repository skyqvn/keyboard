/**
 * @file led.cpp
 * core1 主循环：HSV 色相渐变 + 正弦呼吸亮度，或设置模式蓝色常亮。
 */
#include "led.h"

Adafruit_NeoPixel pixels(1, BUILTIN_LED_PIN, NEO_GRB + NEO_KHZ800);

static volatile bool configModeLED = false;

void ledInit()
{
	pixels.begin();
}

void ledLoop()
{
	static unsigned long lastTime = 0;
	static uint64_t elapsed = 0;
	unsigned long currentTime = millis();
	elapsed += currentTime - lastTime;
	lastTime = currentTime;

	if (configModeLED)
	{
		pixels.setPixelColor(0, pixels.Color(150, 150, 150));
	}
	else
	{
		uint16_t hue = (uint16_t)((elapsed % COLOR_PERIOD_MS) / (float)COLOR_PERIOD_MS * 65535.0);
		float breathProgress = (elapsed % BREATH_PERIOD_MS) / (float)BREATH_PERIOD_MS;
		float breathFactor = (sin(2 * PI * (breathProgress - 0.25)) + 1.0) / 2.0;
		uint8_t brightness = 50 + (uint8_t)(breathFactor * 205);

		pixels.setPixelColor(0, pixels.ColorHSV(hue, 255, brightness));
	}
	pixels.show();
	delay(20);
}

void setConfigModeLED(bool enabled)
{
	configModeLED = enabled;
}