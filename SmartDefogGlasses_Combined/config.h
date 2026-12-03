/*
 * config.h —— MAX6675 + SHT40 合一固件的接线与行为参数
 *              （只需要改这个文件适配你的板子）
 */
#ifndef CONFIG_H
#define CONFIG_H

// ---------- MAX6675 接线（Arduino Uno 硬件 SPI）----------
// 模块 VCC -> 5V      （MAX6675 是 3.0~5.5 V 器件，逻辑也是 5 V 兼容，可直接接）
// 模块 GND -> GND
// 模块 SCK -> D13
// 模块 SO  -> D12     （有的模块标 DO / MISO）
// 模块 CS  -> D10     （有的模块标 SS）
#define MAX_CS_PIN 10

// ---------- SHT40 接线（Arduino Uno 硬件 I2C：SDA = A4，SCL = A5）----------
// 模块 VIN/VCC -> 5V   （只有板上带稳压器 + 电平转换的模块能接 5V）
// 模块 GND     -> GND
// 模块 SDA     -> A4
// 模块 SCL     -> A5
// 裸芯片（DFN 封装的 SHT40）供电上限 3.6 V，只能接 3V3，不能接 5V。
#define SHT40_I2C_ADDRESS 0x44 // 默认地址 0x44；买到 0x45 版本的改这里

// ---------- 采样与上报 ----------
// MAX6675 一次转换约 220 ms；250 ms 读一次，正好每次都是新数据。
// SHT40 单次高重复性测量最长 8.3 ms；1 s 读一次足够，也避免芯片自热影响读数。
#define MAX6675_SAMPLE_PERIOD_MS 250
#define SHT40_SAMPLE_PERIOD_MS 1000

// 串口波特率（电脑端程序默认同样是 115200）
#define SERIAL_BAUD 115200

// ---------- 校准偏移 ----------
// MAX6675 的冷端补偿在芯片内部，不可调；想要更准就做冰水（0 ℃）单点校准，
// 把“读数 - 0”填到这里，例如 -1.25。
#define TEMP_OFFSET_C 0.0f     // 镜片温度（热电偶）偏移
#define ENV_TEMP_OFFSET_C 0.0f // 环境温度（SHT40）偏移
#define RH_OFFSET_PCT 0.0f     // 相对湿度（SHT40）偏移

// ---------- 串口输出格式 ----------
#define SERIAL_FORMAT_CSV 1     // 带标签的 CSV（DATA/ENV 两类行），给电脑端程序解析
#define SERIAL_FORMAT_PLOTTER 2 // 纯数字三列：镜片温度 / 环境温度 / 湿度，给串口绘图器

// 默认给电脑端程序用；想直接看 Arduino IDE 串口绘图器时改成 SERIAL_FORMAT_PLOTTER
#define SERIAL_FORMAT SERIAL_FORMAT_CSV

#endif // CONFIG_H
