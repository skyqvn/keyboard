/**
 * @file cdc_protocol.cpp
 * CDC 二进制协议解析器：帧同步、CRC-8 校验、DTR 模式切换、
 * CONFIG_SET / CONFIG_GET 命令处理。
 */
#include "cdc_protocol.h"
#include "keyboard.h"
#include "led.h"
#include "button.h"
#include "config_store.h"
#include "pico/stdlib.h"

bool configMode = false;
static unsigned long lastActivity = 0;

// ---- 帧解析器状态 ----

enum ParseState
{
	WAIT_SYNC0,
	WAIT_SYNC1,
	READ_VER,
	READ_LEN,
	READ_CMD,
	READ_PAYLOAD,
	READ_CRC
};
static ParseState parseState = WAIT_SYNC0;
static uint8_t frameBuf[256];
static uint8_t frameIdx = 0;
static uint8_t frameVer = 0;
static uint8_t frameLen = 0;
static uint8_t frameCmd = 0;

// ---- CRC-8-ATM ----

/** CRC-8-ATM 校验，多项式 x^8 + x^2 + x + 1 (0x07)，初始值 0x00。 */
static uint8_t crc8(const uint8_t *data, size_t len)
{
	uint8_t crc = 0x00;
	while (len--)
	{
		crc ^= *data++;
		for (uint8_t i = 0; i < 8; i++)
		{
			if (crc & 0x80)
				crc = (crc << 1) ^ 0x07;
			else
				crc <<= 1;
		}
	}
	return crc;
}

// ---- 帧发送 ----

/** 按协议帧格式发送一帧：SYNC0 SYNC1 VER LEN CMD PAYLOAD CRC8。 */
static void sendFrame(uint8_t cmd, const uint8_t *payload, uint8_t len)
{
	uint8_t crcData[3 + len];
	crcData[0] = CDC_PROTO_VER;
	crcData[1] = len;
	crcData[2] = cmd;
	if (len > 0)
		memcpy(crcData + 3, payload, len);
	uint8_t crc = crc8(crcData, sizeof(crcData));

	Serial.write(CDC_SYNC0);
	Serial.write(CDC_SYNC1);
	Serial.write(crcData, sizeof(crcData));
	Serial.write(crc);
}

static void sendACK()
{
	sendFrame(CMD_ACK, nullptr, 0);
}

static void sendNAK(uint8_t errorCode)
{
	sendFrame(CMD_NAK, &errorCode, 1);
}

// ---- CONFIG_SET 处理 ----

/**
 * 解析 CONFIG_SET 载荷并应用到内存和 Flash。
 * 载荷格式：bInterval (1B) + debounce (1B) + BTN0_LEN (1B) + BTN0_KEYS + ... + BTN3_LEN + BTN3_KEYS。
 */
static void applyConfig(const uint8_t *payload, uint8_t len)
{
	if (len < 6)
	{
		sendNAK(NAK_ERR_LEN);
		return;
	}

	uint8_t bInterval = payload[0];
	if (bInterval == 0)
	{
		sendNAK(NAK_ERR_BINTERVAL);
		return;
	}

	uint8_t debounce = payload[1];
	if (debounce == 0)
	{
		sendNAK(NAK_ERR_DEBOUNCE);
		return;
	}

	uint8_t pos = 2;
	uint8_t btnKeys[BUTTON_COUNT][MAX_KEYS_PER_BUTTON];
	uint8_t btnCounts[BUTTON_COUNT];

	for (int i = 0; i < BUTTON_COUNT; i++)
	{
		if (pos >= len)
		{
			sendNAK(NAK_ERR_LEN);
			return;
		}
		uint8_t count = payload[pos++];
		if (count > MAX_KEYS_PER_BUTTON)
		{
			sendNAK(NAK_ERR_KEY_COUNT);
			return;
		}
		if (pos + count > len)
		{
			sendNAK(NAK_ERR_LEN);
			return;
		}
		btnCounts[i] = count;
		for (int j = 0; j < count; j++)
			btnKeys[i][j] = payload[pos++];
	}

	releaseAllKeys();

	usb_hid_poll_interval = bInterval;
	usb_hid.setPollInterval(usb_hid_poll_interval);
	debounceDelayMs = debounce;

	for (int i = 0; i < BUTTON_COUNT; i++)
	{
		buttons[i].keyCount = btnCounts[i];
		for (int j = 0; j < btnCounts[i]; j++)
			buttons[i].keys[j] = btnKeys[i][j];
	}

	saveConfigToFlash();
	sendACK();
}

// ---- 帧分发 ----

/**
 * 校验通过的帧进入此函数，按 CMD 类型分发处理。
 * 同时刷新设置模式超时计时器。
 */
static void handleFrame()
{
	lastActivity = millis();

	if (frameVer != CDC_PROTO_VER)
	{
		sendNAK(NAK_ERR_VER);
		return;
	}

	switch (frameCmd)
	{
	case CMD_CONFIG_SET:
		applyConfig(frameBuf, frameLen);
		break;
	case CMD_CONFIG_GET:
	{
		uint8_t payload[22];
		uint8_t plen = 2;
		payload[0] = usb_hid_poll_interval;
		payload[1] = debounceDelayMs;
		for (int i = 0; i < BUTTON_COUNT; i++)
		{
			payload[plen++] = buttons[i].keyCount;
			for (int j = 0; j < buttons[i].keyCount; j++)
				payload[plen++] = buttons[i].keys[j];
		}
		sendFrame(CMD_CONFIG_SET, payload, plen);
		break;
	}
	default:
		sendNAK(NAK_ERR_CMD);
		break;
	}
}

// ---- 帧解析器 ----

/** 逐字节状态机，从串口读取并解析完整的协议帧。 */
static void cdcParse()
{
	while (Serial.available() > 0)
	{
		uint8_t b = Serial.read();

		switch (parseState)
		{
		case WAIT_SYNC0:
			if (b == CDC_SYNC0)
				parseState = WAIT_SYNC1;
			break;

		case WAIT_SYNC1:
			if (b == CDC_SYNC1)
				parseState = READ_VER;
			else if (b != CDC_SYNC0)
				parseState = WAIT_SYNC0;
			break;

		case READ_VER:
			frameVer = b;
			parseState = READ_LEN;
			break;

		case READ_LEN:
			frameLen = b;
			parseState = READ_CMD;
			break;

		case READ_CMD:
			frameCmd = b;
			frameIdx = 0;
			if (frameLen == 0)
				parseState = READ_CRC;
			else
				parseState = READ_PAYLOAD;
			break;

		case READ_PAYLOAD:
			frameBuf[frameIdx++] = b;
			if (frameIdx >= frameLen)
				parseState = READ_CRC;
			break;

		case READ_CRC:
		{
			uint8_t checkData[3 + frameLen];
			checkData[0] = frameVer;
			checkData[1] = frameLen;
			checkData[2] = frameCmd;
			if (frameLen > 0)
				memcpy(checkData + 3, frameBuf, frameLen);

			if (crc8(checkData, sizeof(checkData)) == b)
				handleFrame();
			else
				sendNAK(NAK_ERR_CRC);
		}
			parseState = WAIT_SYNC0;
			break;
		}
	}
}

// ---- 对外接口 ----

void cdcInit()
{
	parseState = WAIT_SYNC0;
}

/**
 * 由 loop() 每轮调用。
 * 检测 DTR 信号切换模式，在设置模式下处理 CDC 帧并执行超时保护。
 */
void cdcTask()
{
	bool dtr = Serial.dtr();

	if (dtr && !configMode)
	{
		configMode = true;
		lastActivity = millis();
		releaseAllKeys();
		setConfigModeLED(true);
	}
	else if (!dtr && configMode)
	{
		configMode = false;
		releaseAllKeys();
		pixels.clear();
		pixels.show();
		watchdog_reboot(0, 0, 0);
	}

	if (configMode)
	{
		cdcParse();

		if (millis() - lastActivity > CONFIG_TIMEOUT_MS)
		{
			configMode = false;
			releaseAllKeys();
			setConfigModeLED(false);
		}
	}
}

unsigned long cdcLastActivity()
{
	return lastActivity;
}