#include "max6675.h"

#include <SPI.h>

Max6675::Max6675(uint8_t csPin) : _csPin(csPin) {}

void Max6675::begin() {
    pinMode(_csPin, OUTPUT);
    digitalWrite(_csPin, HIGH); // CS 空闲为高
    SPI.begin();                // Uno: SCK=D13, MISO(D12)=SO, MOSI 不用
}

uint16_t Max6675::transfer16() {
    // MAX6675 的时序：SCK 空闲低电平、上升沿采样（MODE0），最高约 4 MHz，
    // 这里用 1 MHz，杜邦线长一点也稳。
    SPI.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));

    digitalWrite(_csPin, LOW);
    delayMicroseconds(10); // tCSS：CS 拉低到第一个时钟沿至少 100 ns

    const uint16_t raw = SPI.transfer16(0x0000);

    digitalWrite(_csPin, HIGH);
    SPI.endTransaction();

    return raw;
}

Max6675Reading Max6675::read() {
    Max6675Reading r;
    r.temperatureC = 0.0f;

    const uint16_t raw = transfer16();

    // 没接上 / 没供电时，SO 恒为 0 或恒为 1
    if (raw == 0x0000 || raw == 0xFFFF) {
        r.faults = MAX6675_FAULT_SPI;
        return r;
    }

    uint8_t f = MAX6675_FAULT_NONE;

    if (raw & 0x0004) {
        // D2：热电偶开路
        f |= MAX6675_FAULT_OPEN;
    }
    if (raw & 0x8000) {
        // D15 应恒为 0，为 1 说明帧错位或不是 MAX6675
        f |= MAX6675_FAULT_FRAME;
    }

    // D14..D3：12 bit 温度，0.25 ℃/LSB
    const uint16_t tempRaw = (raw >> 3) & 0x0FFF;
    r.temperatureC = tempRaw * 0.25f;
    r.faults = f;

    return r;
}
