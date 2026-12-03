#include "sht40.h"

#include <Wire.h>

namespace {

    // SHT40 命令（数据手册 4.5 节）
    constexpr uint8_t CMD_MEASURE_HIGH = 0xFD; // 高重复性测量，时钟拉伸使能
    constexpr uint8_t CMD_READ_SERIAL = 0x89;
    constexpr uint8_t CMD_SOFT_RESET = 0x94;

    // 高重复性测量最长 8.3 ms，留一点余量
    constexpr uint16_t MEASURE_WAIT_MS = 10;

    // CRC-8：多项式 0x31，初值 0xFF，覆盖每个 2 字节数据字
    uint8_t crc8(const uint8_t* data, uint8_t len) {
        uint8_t crc = 0xFF;
        for (uint8_t i = 0; i < len; ++i) {
            crc ^= data[i];
            for (uint8_t bit = 0; bit < 8; ++bit) {
                if (crc & 0x80) {
                    crc = static_cast<uint8_t>((crc << 1) ^ 0x31);
                } else {
                    crc = static_cast<uint8_t>(crc << 1);
                }
            }
        }
        return crc;
    }

    // 发命令，成功返回 true
    bool sendCommand(uint8_t address, uint8_t cmd) {
        Wire.beginTransmission(address);
        Wire.write(cmd);
        return Wire.endTransmission() == 0;
    }

} // namespace

Sht40::Sht40(uint8_t address) : _address(address) {}

void Sht40::begin() {
    Wire.begin();          // Uno 上是固定引脚 A4 (SDA) / A5 (SCL)
    Wire.setClock(100000); // 100 kHz；SHT40 支持到 1 MHz，杜邦线长时 100 kHz 更稳
}

Sht40Reading Sht40::read() {
    Sht40Reading r;
    r.temperatureC = 0.0f;
    r.humidityPct = 0.0f;
    r.faults = SHT40_FAULT_NONE;

    if (!sendCommand(_address, CMD_MEASURE_HIGH)) {
        r.faults = SHT40_FAULT_I2C; // 地址没应答：没供电、接错线、或地址不对
        return r;
    }

    delay(MEASURE_WAIT_MS);

    if (Wire.requestFrom(_address, static_cast<uint8_t>(6)) != 6) {
        r.faults = SHT40_FAULT_I2C;
        return r;
    }

    uint8_t buf[6];
    for (uint8_t i = 0; i < 6; ++i) {
        buf[i] = static_cast<uint8_t>(Wire.read());
    }

    if (crc8(&buf[0], 2) != buf[2]) {
        r.faults |= SHT40_FAULT_CRC_TEMP;
    }
    if (crc8(&buf[3], 2) != buf[5]) {
        r.faults |= SHT40_FAULT_CRC_HUM;
    }
    if (r.faults != SHT40_FAULT_NONE) {
        return r; // 数据不可信，不换算
    }

    const uint16_t rawT = static_cast<uint16_t>((static_cast<uint16_t>(buf[0]) << 8) | buf[1]);
    const uint16_t rawRh = static_cast<uint16_t>((static_cast<uint16_t>(buf[3]) << 8) | buf[4]);

    r.temperatureC = -45.0f + 175.0f * static_cast<float>(rawT) / 65535.0f;
    r.humidityPct = -6.0f + 125.0f * static_cast<float>(rawRh) / 65535.0f;

    // 公式在两端会给出 <0 或 >100 的值（器件规格之外的区间），夹到有效范围
    if (r.humidityPct < 0.0f) {
        r.humidityPct = 0.0f;
    } else if (r.humidityPct > 100.0f) {
        r.humidityPct = 100.0f;
    }

    return r;
}

uint32_t Sht40::serialNumber(bool* ok) {
    if (ok != nullptr) {
        *ok = false;
    }

    if (!sendCommand(_address, CMD_READ_SERIAL)) {
        return 0;
    }
    delay(2);

    if (Wire.requestFrom(_address, static_cast<uint8_t>(6)) != 6) {
        return 0;
    }

    uint8_t buf[6];
    for (uint8_t i = 0; i < 6; ++i) {
        buf[i] = static_cast<uint8_t>(Wire.read());
    }

    if (crc8(&buf[0], 2) != buf[2] || crc8(&buf[3], 2) != buf[5]) {
        return 0;
    }

    if (ok != nullptr) {
        *ok = true;
    }

    return (static_cast<uint32_t>(buf[0]) << 24) | (static_cast<uint32_t>(buf[1]) << 16) |
        (static_cast<uint32_t>(buf[3]) << 8) | static_cast<uint32_t>(buf[4]);
}

void Sht40::softReset() {
    sendCommand(_address, CMD_SOFT_RESET);
    delay(2);
}
