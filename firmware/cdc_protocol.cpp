/**
 * @file cdc_protocol.cpp
 * CDC 二进制协议解析器：帧同步、CRC-8 校验、DTR 模式切换、
 * CONFIG_SET / CONFIG_GET 命令处理。
 */
#include "cdc_protocol.h"
#include "config.h"
#include "keyboard.h"
#include "led.h"
#include "button.h"
#include "config_store.h"
#include "pico/stdlib.h"

bool configMode = false;

// ---- 帧解析器状态 ----

enum class ParseState : uint8_t
{
	WaitSync0,
	WaitSync1,
	ReadVer,
	ReadLen,
	ReadCmd,
	ReadPayload,
	ReadCrc
};
static ParseState parseState = ParseState::WaitSync0;
static uint8_t frameBuf[CDC_FRAME_BUF_SIZE];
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
	uint8_t crcData[CDC_FRAME_HEADER_SIZE + len];
	crcData[0] = CDC_PROTO_VER;
	crcData[1] = len;
	crcData[2] = cmd;
	if (len > 0)
		memcpy(crcData + CDC_FRAME_HEADER_SIZE, payload, len);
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
	if (len < CONFIG_SET_MIN_LEN)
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

	uint8_t pos = CONFIG_HEADER_SIZE;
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

	usb_hid_poll_interval = bInterval;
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
		uint8_t payload[CONFIG_GET_PAYLOAD_LEN];
		uint8_t plen = CONFIG_HEADER_SIZE;
		payload[0] = usb_hid_poll_interval;
		payload[1] = debounceDelayMs;
		for (auto &btn : buttons)
		{
			payload[plen++] = btn.keyCount;
			for (int j = 0; j < btn.keyCount; j++)
				payload[plen++] = btn.keys[j];
		}
		sendFrame(CMD_CONFIG_GET, payload, plen);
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
		case ParseState::WaitSync0:
			if (b == CDC_SYNC0)
				parseState = ParseState::WaitSync1;
			break;

		case ParseState::WaitSync1:
			if (b == CDC_SYNC1)
				parseState = ParseState::ReadVer;
			else if (b != CDC_SYNC0)
				parseState = ParseState::WaitSync0;
			break;

		case ParseState::ReadVer:
			frameVer = b;
			parseState = ParseState::ReadLen;
			break;

		case ParseState::ReadLen:
			frameLen = b;
			parseState = ParseState::ReadCmd;
			break;

		case ParseState::ReadCmd:
			frameCmd = b;
			frameIdx = 0;
			if (frameLen == 0)
				parseState = ParseState::ReadCrc;
			else
				parseState = ParseState::ReadPayload;
			break;

		case ParseState::ReadPayload:
			frameBuf[frameIdx++] = b;
			if (frameIdx >= frameLen)
				parseState = ParseState::ReadCrc;
			break;

		case ParseState::ReadCrc:
		{
			uint8_t checkData[CDC_FRAME_HEADER_SIZE + frameLen];
			checkData[0] = frameVer;
			checkData[1] = frameLen;
			checkData[2] = frameCmd;
			if (frameLen > 0)
				memcpy(checkData + CDC_FRAME_HEADER_SIZE, frameBuf, frameLen);

			if (crc8(checkData, sizeof(checkData)) == b)
				handleFrame();
			else
				sendNAK(NAK_ERR_CRC);
		}
			parseState = ParseState::WaitSync0;
			break;
		}
	}
}

// ---- 对外接口 ----

void cdcInit()
{
	parseState = ParseState::WaitSync0;
}

void reboot()
{
	releaseAllKeys();
	pixels.clear();
	pixels.show();
	watchdog_reboot(0, 0, 0);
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
		releaseAllKeys();
		setConfigModeLED(true);
	}
	else if (!dtr && configMode)
	{
		reboot();
	}

	if (configMode)
	{
		cdcParse();
	}
}
