/*
 * config.h —— SHT40 接线与行为参数（只需要改这个文件适配你的板子）
 */
#ifndef CONFIG_H
#define CONFIG_H

// ---------- SHT40 接线（Arduino Uno 硬件 I2C：SDA = A4，SCL = A5）----------
// 模块 VIN/VCC -> 5V   （只有板上带稳压器 + 电平转换的模块能接 5V）
// 模块 GND     -> GND
// 模块 SDA     -> A4
// 模块 SCL     -> A5
// 裸芯片（DFN 封装的 SHT40）供电上限 3.6 V，只能接 3V3，不能接 5V。
#define SHT40_I2C_ADDRESS 0x44 // 默认地址 0x44；买到 0x45 版本的改这里

// ---------- 采样与上报 ----------
// SHT40 单次高重复性测量最长 8.3 ms。1 s 读一次足够，也避免芯片自热影响读数。
#define SHT40_SAMPLE_PERIOD_MS 1000

// 串口波特率（电脑端串口监视器/上位机用同一个值）
#define SERIAL_BAUD 115200

// ---------- 校准偏移 ----------
// 原始公式：T = -45 + 175 * S_T / 65535，RH = -6 + 125 * S_RH / 65535
// 个体误差通常 ±0.2 ℃ / ±1.8 %RH，需要时按参考表填偏移。
#define TEMP_OFFSET_C 0.0f
#define RH_OFFSET_PCT 0.0f

// ---------- 串口输出格式 ----------
#define SERIAL_FORMAT_CSV 1     // 带标签的 CSV，给电脑端程序解析
#define SERIAL_FORMAT_PLOTTER 2 // 纯数字两列（温度 / 湿度），给 Arduino IDE 串口绘图器

// 默认给电脑端程序用；想直接看串口绘图器时改成 SERIAL_FORMAT_PLOTTER
#define SERIAL_FORMAT SERIAL_FORMAT_CSV

#endif // CONFIG_H
