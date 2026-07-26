#ifndef CONFIG_H
#define CONFIG_H

#include <Arduino.h>

// --- 引脚定义 ---
#define BUILTIN_LED_PIN 16
#define BTN0_PIN 15
#define BTN1_PIN 14
#define BTN2_PIN 8
#define BTN3_PIN 7

// --- 按键约束 ---
#define MAX_KEYS_PER_BUTTON 4
#define MAX_HID_KEYS 6
#define BUTTON_COUNT 4
#define DEBOUNCE_DELAY_MS 10

// --- 按键去抖时长（全局变量） ---
extern uint8_t debounceDelayMs;

// --- LED 呼吸灯周期 ---
#define COLOR_PERIOD_MS 60'000
#define BREATH_PERIOD_MS 4'000
#define LED_COUNT 1
#define LED_INDEX 0
#define LED_LOOP_DELAY_MS 20
#define LED_BRIGHTNESS_MIN 50
#define LED_BRIGHTNESS_RANGE 205
#define LED_CONFIG_BRIGHTNESS 150

// --- CDC 协议 ---
#define CDC_SYNC0 0xAA
#define CDC_SYNC1 0x55
#define CDC_PROTO_VER 0x01
#define CMD_CONFIG_SET 0x01
#define CMD_CONFIG_GET 0x02
#define CMD_ACK 0xF0
#define CMD_NAK 0xF1

// --- CDC 帧结构 ---
#define CDC_FRAME_HEADER_SIZE 3 // VER + LEN + CMD
#define CDC_FRAME_BUF_SIZE 256
#define CONFIG_HEADER_SIZE 2 // bInterval + debounce
#define CONFIG_SET_MIN_LEN (CONFIG_HEADER_SIZE + BUTTON_COUNT)
#define CONFIG_GET_PAYLOAD_LEN (CONFIG_HEADER_SIZE + BUTTON_COUNT * (1 + MAX_KEYS_PER_BUTTON))

// --- NAK 错误码 ---
#define NAK_ERR_CRC 0x01
#define NAK_ERR_BINTERVAL 0x02
#define NAK_ERR_KEY_COUNT 0x03
#define NAK_ERR_CMD 0x04
#define NAK_ERR_LEN 0x05
#define NAK_ERR_VER 0x06
#define NAK_ERR_DEBOUNCE 0x07

// --- Flash 文件系统 ---
#define CONFIG_DIR "/config"
#define CONFIG_FILE_VERSION 0x01

// --- 全局变量声明 ---
extern int usb_hid_poll_interval;

#endif
