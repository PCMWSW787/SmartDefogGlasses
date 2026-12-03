/*
 * SmartDefogGlasses —— MAX6675 热电偶测温，经 USB 串口送到电脑显示
 *
 * 硬件：Arduino Uno + MAX6675 模块 + K 型热电偶
 * 接线见同目录 config.h 与仓库根目录 README.md
 *
 * 串口协议（默认，115200 8N1）：
 *   DATA,<板载毫秒>,<测点温度℃>,<故障位>
 *   例：DATA,12345,36.25,0
 *   故障位：0=正常 1=热电偶开路 2=SPI 无应答 4=帧错位
 *   以 '#' 开头的行是说明信息，可忽略。
 *
 * MAX6675 没有冷端温度输出（补偿在芯片内部），所以这里只上报一个温度。
 *
 * 注意：Uno 通过 USB 连上电脑时会自动复位一次，前 1~2 秒的数据可能不完整，
 *       电脑端程序会忽略这些行。
 */

#include <SPI.h>

#include "config.h"
#include "max6675.h"

Max6675 g_thermocouple(MAX_CS_PIN);

static uint32_t g_lastSampleMs = 0;

static void publish(const Max6675Reading& r);

void setup() {
    Serial.begin(SERIAL_BAUD);

    g_thermocouple.begin();

    Serial.println(F("# SmartDefogGlasses / MAX6675 bridge v2.0"));
    Serial.print(F("# MAX6675: CS=D"));
    Serial.print(MAX_CS_PIN);
    Serial.println(F(", SCK=D13, SO=D12"));
    Serial.println(F("# DATA,ms,temperature_C,faults"));
    Serial.println(F("# faults: 1=open 2=SPI 4=frame"));

    g_lastSampleMs = millis();
}

void loop() {
    const uint32_t now = millis();

    // 用无符号减法处理 millis() 溢出
    if ((uint32_t)(now - g_lastSampleMs) < MAX6675_SAMPLE_PERIOD_MS) {
        return;
    }
    g_lastSampleMs = now;

    publish(g_thermocouple.read());
}

static void publish(const Max6675Reading& r) {
    const float tempC = r.temperatureC + TEMP_OFFSET_C;

#if SERIAL_FORMAT == SERIAL_FORMAT_PLOTTER
    // 串口绘图器模式：一列纯数字
    Serial.print(tempC, 2);
    Serial.println();
#else
    Serial.print(F("DATA,"));
    Serial.print(millis());
    Serial.print(',');
    Serial.print(tempC, 2);
    Serial.print(',');
    Serial.println(r.faults);
#endif
}
