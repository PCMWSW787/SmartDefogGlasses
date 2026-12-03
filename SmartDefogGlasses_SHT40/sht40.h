/*
 * sht40.h —— SHT40 温湿度传感器驱动（I2C，不依赖第三方库）
 *
 * 一次测量：发 1 字节命令 0xFD（高重复性）-> 等 8.3 ms -> 读 6 字节
 *   buf[0..1] : 温度原始值，buf[2] = CRC
 *   buf[3..4] : 湿度原始值，buf[5] = CRC
 *   T  = -45 + 175 * S_T  / 65535  (℃)
 *   RH = -6  + 125 * S_RH / 65535  (%，有效范围 0~100)
 *
 * SHT40 量程：-40~125 ℃，0~100 %RH，精度 ±0.2 ℃ / ±1.8 %RH（典型值）。
 * 加热器（0x1D/0x36/0x39/0x32/0x15/0x2A）本驱动不使用。
 */
#ifndef SHT40_H
#define SHT40_H

#include <Arduino.h>

// 故障位（某位为 1 表示存在该故障）
enum {
    SHT40_FAULT_NONE = 0,
    SHT40_FAULT_CRC_TEMP = 1 << 0, // 温度字 CRC 校验失败
    SHT40_FAULT_CRC_HUM = 1 << 1,  // 湿度字 CRC 校验失败
    SHT40_FAULT_I2C = 1 << 2       // 地址没应答 / 读回字节数不足，芯片没连上
};

struct Sht40Reading {
    float temperatureC; // ℃
    float humidityPct;  // %RH，已夹到 0~100
    uint8_t faults;     // 0 = 正常
};

class Sht40 {
public:
    explicit Sht40(uint8_t address = 0x44);

    // 初始化 I2C（Uno：SDA = A4，SCL = A5），100 kHz
    void begin();

    // 读一次温湿度
    Sht40Reading read();

    // 读 32 bit 序列号，用来确认芯片确实在应答；失败返回 0 并把 *ok 置 false
    uint32_t serialNumber(bool* ok = nullptr);

    // 软复位（命令 0x94），复位后约 1 ms 才能再次通信
    void softReset();

private:
    uint8_t _address;
};

#endif // SHT40_H
