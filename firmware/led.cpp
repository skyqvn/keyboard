/**
 * @file led.cpp
 * core1 主循环：HSV 色相渐变 + 正弦呼吸亮度，或设置模式白色常亮。
 */
#include <atomic>
#include "led.h"

using namespace std;

Adafruit_NeoPixel pixels(LED_COUNT, BUILTIN_LED_PIN, NEO_GRB + NEO_KHZ800);

atomic<bool> configModeLED{false};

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

	if (configModeLED.load())
	{
		pixels.setPixelColor(LED_INDEX, pixels.Color(LED_CONFIG_BRIGHTNESS, LED_CONFIG_BRIGHTNESS, LED_CONFIG_BRIGHTNESS));
	}
	else
	{
		uint16_t hue = static_cast<uint16_t>((elapsed % COLOR_PERIOD_MS) / static_cast<float>(COLOR_PERIOD_MS) * 65535.0f);
		float breathProgress = (elapsed % BREATH_PERIOD_MS) / static_cast<float>(BREATH_PERIOD_MS);
		float breathFactor = (sin(2 * PI * (breathProgress - 0.25f)) + 1.0f) / 2.0f;
		uint8_t brightness = LED_BRIGHTNESS_MIN + static_cast<uint8_t>(breathFactor * LED_BRIGHTNESS_RANGE);

		pixels.setPixelColor(LED_INDEX, pixels.ColorHSV(hue, 255, brightness));
	}
	pixels.show();
	delay(LED_LOOP_DELAY_MS);
}

void setConfigModeLED(bool enabled)
{
	configModeLED.store(enabled);
}
