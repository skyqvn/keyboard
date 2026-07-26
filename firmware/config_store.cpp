/**
 * @file config_store.cpp
 * 使用 LittleFS 将配置持久化到 Flash 的 /config/ 目录，
 * 每个参数独立一个文件，version 文件作为原子性完成标记。
 */
#include "config_store.h"
#include "button.h"
#include "config.h"
#include <LittleFS.h>

static int readFile(const char *path, uint8_t *buf, int maxLen)
{
	File f = LittleFS.open(path, "r");
	if (!f)
		return 0;

	int len = f.size();
	if (len > maxLen)
		len = maxLen;
	if (len > 0)
		len = f.read(buf, len);
	f.close();
	return len;
}

static bool writeFile(const char *path, const uint8_t *data, int len)
{
	File f = LittleFS.open(path, "w");
	if (!f)
		return false;

	if (len > 0)
	{
		int written = f.write(data, len);
		f.close();
		return written == len;
	}
	f.close();
	return true;
}

bool loadConfigFromFlash()
{
	if (!LittleFS.begin())
		return false;

	if (CONFIG_DIR[0] != '\0')
		LittleFS.mkdir(CONFIG_DIR);

	File vf = LittleFS.open(CONFIG_DIR "/version", "r");
	if (!vf)
	{
		LittleFS.end();
		return false;
	}
	uint8_t ver = vf.read();
	vf.close();
	if (ver != CONFIG_FILE_VERSION)
	{
		LittleFS.end();
		return false;
	}

	uint8_t binterval;
	if (readFile(CONFIG_DIR "/binterval", &binterval, 1) != 1)
	{
		LittleFS.end();
		return false;
	}
	usb_hid_poll_interval = binterval;

	uint8_t debounce;
	if (readFile(CONFIG_DIR "/debounce", &debounce, 1) == 1)
		debounceDelayMs = debounce;
	else
		debounceDelayMs = DEBOUNCE_DELAY_MS;

	for (int i = 0; i < BUTTON_COUNT; i++)
	{
		char path[16];
		snprintf(path, sizeof(path), CONFIG_DIR "/btn%d", i);

		int len = readFile(path, buttons[i].keys, MAX_KEYS_PER_BUTTON);
		buttons[i].keyCount = len;
	}

	LittleFS.end();
	return true;
}

void saveConfigToFlash()
{
	LittleFS.begin();
	if (CONFIG_DIR[0] != '\0')
		LittleFS.mkdir(CONFIG_DIR);

	uint8_t binterval = usb_hid_poll_interval;
	writeFile(CONFIG_DIR "/binterval", &binterval, 1);

	uint8_t debounce = debounceDelayMs;
	writeFile(CONFIG_DIR "/debounce", &debounce, 1);

	for (int i = 0; i < BUTTON_COUNT; i++)
	{
		char path[16];
		snprintf(path, sizeof(path), CONFIG_DIR "/btn%d", i);
		writeFile(path, buttons[i].keys, buttons[i].keyCount);
	}

	// version 文件最后写入，作为配置完整性的原子标记
	uint8_t ver = CONFIG_FILE_VERSION;
	writeFile(CONFIG_DIR "/version", &ver, 1);

	LittleFS.end();
}
