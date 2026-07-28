#pragma once

#include <Arduino.h>

// --- 引脚定义 ---
constexpr uint8_t BUILTIN_LED_PIN = 16;
constexpr uint8_t BTN0_PIN = 15;
constexpr uint8_t BTN1_PIN = 14;
constexpr uint8_t BTN2_PIN = 8;
constexpr uint8_t BTN3_PIN = 7;

// --- HID 轮询间隔 ---
constexpr uint8_t HID_POLL_INTERVAL_MS = 1;

// --- 按键约束 ---
constexpr uint8_t MAX_KEYS_PER_BUTTON = 4;
constexpr uint8_t MAX_HID_KEYS = 6;
constexpr uint8_t BUTTON_COUNT = 4;
constexpr uint8_t DEBOUNCE_DELAY_MS = 20;

// --- 按键去抖时长（全局变量） ---
extern uint8_t debounceDelayMs;

// --- LED 呼吸灯周期 ---
constexpr uint32_t COLOR_PERIOD_MS = 60'000;
constexpr uint32_t BREATH_PERIOD_MS = 4'000;
constexpr uint8_t LED_COUNT = 1;
constexpr uint8_t LED_INDEX = 0;
constexpr uint8_t LED_LOOP_DELAY_MS = 20;
constexpr uint8_t LED_BRIGHTNESS_MIN = 50;
constexpr uint8_t LED_BRIGHTNESS_RANGE = 205;
constexpr uint8_t LED_CONFIG_BRIGHTNESS = 150;

// --- CDC 协议 ---
constexpr uint8_t CDC_SYNC0 = 0xAA;
constexpr uint8_t CDC_SYNC1 = 0x55;
constexpr uint8_t CDC_PROTO_VER = 0x01;
constexpr uint8_t CMD_CONFIG_SET = 0x01;
constexpr uint8_t CMD_CONFIG_GET = 0x02;
constexpr uint8_t CMD_ACK = 0xF0;
constexpr uint8_t CMD_NAK = 0xF1;

// --- CDC 帧结构 ---
constexpr uint8_t CDC_FRAME_HEADER_SIZE = 3; // VER + LEN + CMD
constexpr uint8_t CDC_FRAME_BUF_SIZE = 255;
constexpr uint8_t CONFIG_HEADER_SIZE = 2; // bInterval + debounce
constexpr uint8_t CONFIG_SET_MIN_LEN = CONFIG_HEADER_SIZE + BUTTON_COUNT;
constexpr uint8_t CONFIG_GET_PAYLOAD_LEN = CONFIG_HEADER_SIZE + BUTTON_COUNT * (1 + MAX_KEYS_PER_BUTTON);

// --- NAK 错误码 ---
constexpr uint8_t NAK_ERR_CRC = 0x01;
constexpr uint8_t NAK_ERR_BINTERVAL = 0x02;
constexpr uint8_t NAK_ERR_KEY_COUNT = 0x03;
constexpr uint8_t NAK_ERR_CMD = 0x04;
constexpr uint8_t NAK_ERR_LEN = 0x05;
constexpr uint8_t NAK_ERR_VER = 0x06;
constexpr uint8_t NAK_ERR_DEBOUNCE = 0x07;

// --- Flash 文件系统 ---
// 保留为宏以支持 C 字符串字面量拼接（如 CONFIG_DIR "/version"）
#define CONFIG_DIR "/config"
constexpr uint8_t CONFIG_FILE_VERSION = 0x01;

// --- 全局变量声明 ---
extern int usb_hid_poll_interval;
