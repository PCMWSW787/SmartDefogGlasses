/*
 * Max6675_RawDump —— MAX6675 原始数据诊断
 *
 * 用法：上传后打开串口监视器（115200），每 0.5 秒输出一帧。
 *
 * 判读要点：
 * 1) 正常帧 D15 恒为 0、D1 恒为 0；出现 !!D15-SET 说明位错位/不是 MAX6675。
 * 2) 出现 !!NO-DATA（全 0 或全 1）是没接到芯片。
 * 3) 冰水（0 ℃）里应读 0 ±1 ℃；偏差写进主程序 config.h 的 TEMP_OFFSET_C。
 */

#include <SPI.h>

#define CS_PIN 10 // 和主程序 config.h 的 MAX_CS_PIN 一致

static uint16_t readFrame() {
    SPI.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
    digitalWrite(CS_PIN, LOW);
    delayMicroseconds(10);
    const uint16_t raw = SPI.transfer16(0x0000);
    digitalWrite(CS_PIN, HIGH);
    SPI.endTransaction();
    return raw;
}

void setup() {
    Serial.begin(115200);
    pinMode(CS_PIN, OUTPUT);
    digitalWrite(CS_PIN, HIGH);
    SPI.begin();

    Serial.println(F("# MAX6675 raw diagnostic"));
    Serial.println(F("# RAW=0x.... temp=..C open=.. id=.. (D15 must be 0, D1 must be 0)"));
}

void loop() {
    const uint16_t raw = readFrame();

    const uint16_t tempRaw = (raw >> 3) & 0x0FFF;
    const float tempC = tempRaw * 0.25f;

    char hexbuf[8];
    snprintf(hexbuf, sizeof(hexbuf), "%04X", raw);

    Serial.print(F("RAW=0x"));
    Serial.print(hexbuf);

    Serial.print(F("  tempRaw="));
    Serial.print(tempRaw);

    Serial.print(F("  temp="));
    Serial.print(tempC, 2);

    Serial.print(F("C  open="));
    Serial.print((raw & 0x0004) ? 1 : 0);

    Serial.print(F("  id="));
    Serial.print((raw & 0x0002) ? 1 : 0);

    if (raw & 0x8000) {
        Serial.print(F("  !!D15-SET"));
    }
    if (raw & 0x0002) {
        Serial.print(F("  !!ID-NOT-MAX6675"));
    }
    if (raw == 0x0000 || raw == 0xFFFF) {
        Serial.print(F("  !!NO-DATA"));
    }

    Serial.println();
    delay(500);
}
