/*
 * max6675.h —— MAX6675 K 型热电偶放大器驱动（不依赖第三方库）
 *
 * MAX6675 通过只读 SPI 输出 16 bit：
 *   D15      : 固定为 0（判断帧是否对齐用）
 *   D14..D3  : 12 bit 温度，LSB = 0.25 ℃，0~1023.75 ℃
 *   D2       : 热电偶开路标志（1 = 开路）
 *   D1       : 器件 ID，MAX6675 固定为 0
 *   D0       : 保留
 *
 * 注意：MAX6675 没有独立的冷端温度输出，冷端补偿在芯片内部完成，
 *       所以电脑端只能显示测点温度。
 */
#ifndef MAX6675_H
#define MAX6675_H

#include <Arduino.h>

// 故障位（与电脑端协议一致，某位为 1 表示存在该故障）
enum {
    MAX6675_FAULT_NONE = 0,
    MAX6675_FAULT_OPEN = 1 << 0, // 热电偶开路 / 没接好
    MAX6675_FAULT_SPI = 1 << 1,  // 读到全 0 / 全 1，芯片没在应答
    MAX6675_FAULT_FRAME = 1 << 2 // 帧结构不对（D15 应为 0，说明位偏移或不是 MAX6675）
};

struct Max6675Reading {
    float temperatureC; // 测点温度，分辨率 0.25 ℃
    uint8_t faults;     // 0 = 正常
};

class Max6675 {
public:
    explicit Max6675(uint8_t csPin);

    // 初始化 CS 引脚与 SPI（MODE0，1 MHz，MSB first）
    void begin();

    // 读一次转换结果
    Max6675Reading read();

private:
    uint8_t _csPin;

    // 拉低 CS，读 16 bit，再拉高 CS
    uint16_t transfer16();
};

#endif // MAX6675_H
