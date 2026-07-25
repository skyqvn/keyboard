# RP2040 可编程快捷键键盘 (Keyboard Advanced RP2)
[English](README.md) | 中文

基于 **Raspberry Pi Pico (RP2040)** 的 USB HID 可编程快捷键键盘固件。通过上位机 USB CDC 串口下发配置，4 个物理按键的键值映射可实时在线修改，无需重新烧录固件。

---

## ✨ 功能特性

- **4 个物理按键**，每个按键支持最多 4 键组合（含修饰键），模拟键盘快捷键
- **USB CDC 二进制协议**，通过串口实时下发按键配置，即改即生效
- **DTR 信号自动切换模式**：打开 COM 口进入设置模式，关闭 COM 口恢复键盘模式
- **WS2812 幻彩 LED**：正常模式呼吸彩虹灯效，设置模式蓝色常亮指示
- **配置持久化**：基于 LittleFS 将按键映射、轮询间隔、去抖时间写入板载 Flash，断电不丢失
- **双核并行**：Core0 处理 HID 键盘 + CDC 协议，Core1 独立驱动 LED 动画
- **可配置参数**：
  - `bInterval` — USB HID 轮询间隔（1~255ms），影响按键响应延迟
  - `debounce` — 按键去抖时间（ms）
  - 每个按键的 HID 键值序列（支持组合键）

---

## 🛠 硬件要求

| 组件 | 说明                                      |
| ---- | ----------------------------------------- |
| 主控 | Raspberry Pi Pico (RP2040)                |
| 按键 | 4 个轻触开关，分别接 GPIO 15, 14, 8, 7    |
| LED  | 1 颗 WS2812B (NeoPixel)，接 GPIO 16       |
| 连接 | 按键一端接 GPIO，另一端接 GND（内部上拉） |

---

## 📦 软件依赖

- [Arduino-Pico](https://github.com/earlephilhower/arduino-pico) (RP2040 核心板支持)
- [Adafruit TinyUSB](https://github.com/adafruit/Adafruit_TinyUSB_Arduino) (USB HID 协议栈)
- [Adafruit NeoPixel](https://github.com/adafruit/Adafruit_NeoPixel) (WS2812 驱动)
- [LittleFS](https://github.com/earlephilhower/arduino-pico-littlefs-plugin) (Flash 文件系统)

---

## 🚀 快速开始

1. 使用 Arduino IDE 或 PlatformIO 打开 `firmware/firmware.ino`
2. 选择开发板：**Raspberry Pi Pico (RP2040)**
3. USB Stack 选择 **TinyUSB**
4. 编译并烧录到 Pico
5. 插入 USB 后，设备枚举为 **USB HID 键盘**
6. 打开 COM 口进入设置模式，使用上位机工具下发配置（参考 [cdc_protocol_spec.md](cdc_protocol_spec.md)）

---

## 📡 CDC 配置协议

项目定义了一套自描述的二进制帧协议，用于上位机与单片机之间的配置通信：

- **同步头** `0xAA 0x55` 保证帧对齐
- **CRC-8-ATM** 校验保证数据完整性
- 支持 `CONFIG_SET`（下发配置）、`CONFIG_GET`（回读配置）、`ACK`/`NAK`（应答）

详细协议规范见 [cdc_protocol_spec.md](cdc_protocol_spec.md)

---

## 📁 项目结构

```
keyboard_advanced_rp2/
├── firmware/
│   ├── firmware.ino          # 主入口：setup() / loop() / setup1() / loop1()
│   ├── config.h              # 引脚定义、协议常量、全局配置参数
│   ├── button.h              # Button 结构体声明
│   ├── button.cpp            # 按键去抖、状态变化检测、触发 HID 报告
│   ├── keyboard.h            # USB HID 键盘接口声明
│   ├── keyboard.cpp          # HID 键盘报告生成：活跃按键集管理、修饰键分离
│   ├── led.h                 # WS2812 LED 接口声明（运行于 Core1）
│   ├── led.cpp               # 呼吸彩虹灯效 + 设置模式白色常亮
│   ├── cdc_protocol.h        # CDC 二进制协议接口声明（运行于 Core0）
│   ├── cdc_protocol.cpp      # 帧解析状态机、CRC-8 校验、DTR 模式切换
│   ├── config_store.h        # Flash 持久化配置接口声明
│   ├── config_store.cpp      # LittleFS 读写 /kb/ 目录下各配置文件
│   ├── sketch.yaml           # Arduino CLI 构建配置
│   └── libraries/            # 本地依赖库（Adafruit_NeoPixel、TinyUSB、LittleFS、SPI）
├── cdc_protocol_spec.md      # CDC 二进制协议完整技术规范
├── cdc_protocol_spec.pdf     # 协议规范 PDF 版本
├── README.md                 # 项目说明
└── .gitignore                # 忽略构建产物与 IDE 配置
```

| 文件               | 职责                                                                              |
| ------------------ | --------------------------------------------------------------------------------- |
| `firmware.ino`     | 双核调度入口：Core0 跑按键扫描 + CDC 协议，Core1 跑 LED 动画                      |
| `config.h`         | 所有可调参数集中定义：引脚、协议常量、超时、按键数量上限等                        |
| `button.cpp`       | 软件去抖 + 状态机，按下时调用 `addKey()`，松开时调用 `removeKey()`                |
| `keyboard.cpp`     | 管理最多 6 键 + 修饰键的活跃按键集，自动区分修饰键与普通键，发送标准 HID 键盘报告 |
| `led.cpp`          | HSV 色相渐变 + 正弦波呼吸亮度，在 Core1 独立循环，不阻塞 Core0                    |
| `cdc_protocol.cpp` | 逐字节状态机解析二进制帧，DTR 信号控制模式切换，5 秒无帧超时自动退出设置模式      |
| `config_store.cpp` | 使用 LittleFS 将每个参数独立存储为文件，`version` 文件作为原子写入标记            |

---

## 🎯 默认按键映射

| 按键 | GPIO | 默认功能   |
| ---- | ---- | ---------- |
| BTN0 | 15   | ← (左箭头) |
| BTN1 | 14   | ↓ (下箭头) |
| BTN2 | 8    | ↑ (上箭头) |
| BTN3 | 7    | → (右箭头) |

可通过 CDC 协议在运行时修改为任意组合键（如 `Ctrl+C`、`Alt+Tab`、`Win+Shift+S` 等）。

---

## 📄 License

MIT License
