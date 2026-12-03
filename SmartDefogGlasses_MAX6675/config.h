/*
 * config.h —— 接线与行为参数（只需要改这个文件适配你的板子）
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

// ---------- 采样与上报 ----------
// MAX6675 一次转换约 220 ms；250 ms 读一次，正好每次都是新数据。
#define MAX6675_SAMPLE_PERIOD_MS 250

// 串口波特率（电脑端程序默认同样是 115200）
#define SERIAL_BAUD 115200

// ---------- 校准偏移 ----------
// MAX6675 的冷端补偿在芯片内部，不可调，个体误差常见 ±1~2 ℃。
// 想要更准就做冰水（0 ℃）单点校准：把“读数 - 0”填到这里，例如 -1.25。
#define TEMP_OFFSET_C 0.0f

// ---------- 串口输出格式 ----------
#define SERIAL_FORMAT_CSV 1     // 带标签的 CSV，给电脑端程序解析
#define SERIAL_FORMAT_PLOTTER 2 // 纯数字一列，给 Arduino IDE 的“串口绘图器”

// 默认给电脑端程序用；想直接看 Arduino 串口绘图器时改成 SERIAL_FORMAT_PLOTTER
#define SERIAL_FORMAT SERIAL_FORMAT_CSV

#endif // CONFIG_H
