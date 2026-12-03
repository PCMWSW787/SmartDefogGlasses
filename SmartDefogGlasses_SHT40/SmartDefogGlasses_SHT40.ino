/*
 * SmartDefogGlasses —— SHT40 温湿度采集，经 USB 串口送到电脑
 *
 * 硬件：Arduino Uno + SHT40 模块
 * 接线：VIN/VCC -> 5V（裸芯片只能接 3V3）、GND -> GND、SDA -> A4、SCL -> A5
 *       详见同目录 config.h 与 README.md
 *
 * 串口协议（115200 8N1）：
 *   ENV,<板载毫秒>,<温度℃>,<相对湿度%RH>,<故障位>
 *   例：ENV,1523,26.43,48.71,0
 *   故障位：0=正常 1=温度 CRC 错 2=湿度 CRC 错 4=I2C 无应答
 *   以 '#' 开头的行是说明信息，可忽略。
 *
 * Uno 通过 USB 连上电脑时会自动复位一次，串口监视器刚打开的前 1~2 秒可能有乱码。
 */

#include <Wire.h>

#include "config.h"
#include "sht40.h"

Sht40 g_sensor(SHT40_I2C_ADDRESS);

static uint32_t g_lastSampleMs = 0;

static void publish(const Sht40Reading& r);

void setup() {
    Serial.begin(SERIAL_BAUD);

    g_sensor.begin();

    Serial.println(F("# SmartDefogGlasses / SHT40 bridge v1.0"));

    // 读序列号：读得到说明 I2C 通了，读不到就是接线/供电/地址的问题
    bool ok = false;
    const uint32_t sn = g_sensor.serialNumber(&ok);
    Serial.print(F("# SHT40 @0x"));
    Serial.print(SHT40_I2C_ADDRESS, HEX);
    if (ok) {
        Serial.print(F(" sn=0x"));
        Serial.print(sn, HEX);
    } else {
        Serial.print(F(" (no response)"));
    }
    Serial.println();

    Serial.println(F("# ENV,ms,temperature_C,humidity_RH,faults"));
    Serial.println(F("# faults: 1=CRC(temp) 2=CRC(hum) 4=I2C"));

    g_lastSampleMs = millis();
}

void loop() {
    const uint32_t now = millis();

    // 用无符号减法处理 millis() 溢出
    if ((uint32_t)(now - g_lastSampleMs) < SHT40_SAMPLE_PERIOD_MS) {
        return;
    }
    g_lastSampleMs = now;

    publish(g_sensor.read());
}

static void publish(const Sht40Reading& r) {
    float tempC = r.temperatureC + TEMP_OFFSET_C;
    float rhPct = r.humidityPct + RH_OFFSET_PCT;

    if (rhPct < 0.0f) {
        rhPct = 0.0f;
    } else if (rhPct > 100.0f) {
        rhPct = 100.0f;
    }

#if SERIAL_FORMAT == SERIAL_FORMAT_PLOTTER
    // 串口绘图器模式：两列纯数字，温度 / 湿度各一条曲线
    Serial.print(tempC, 2);
    Serial.print('\t');
    Serial.println(rhPct, 2);
#else
    Serial.print(F("ENV,"));
    Serial.print(millis());
    Serial.print(',');
    Serial.print(tempC, 2);
    Serial.print(',');
    Serial.print(rhPct, 2);
    Serial.print(',');
    Serial.println(r.faults);
#endif
}
