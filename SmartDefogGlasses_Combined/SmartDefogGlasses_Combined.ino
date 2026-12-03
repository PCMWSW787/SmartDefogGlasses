/*
 * SmartDefogGlasses —— MAX6675 + SHT40 双传感器合一固件（Arduino Uno）
 *
 * 硬件：Arduino Uno + MAX6675 模块 + K 型热电偶 + SHT40 模块
 *   MAX6675 走硬件 SPI：SCK=D13, SO=D12, CS=D10（可改 config.h 的 MAX_CS_PIN）
 *   SHT40   走硬件 I2C：SDA=A4,  SCL=A5,  地址 0x44（可改 config.h）
 *   两套总线互不冲突，同时接在同一块 Uno 上，经同一条 USB 串口上报。
 *
 * 串口协议（默认 CSV，115200 8N1）：
 *   DATA,<板载毫秒>,<镜片温度℃>,<故障位>            每 250 ms 一行（MAX6675）
 *   ENV,<板载毫秒>,<环境温度℃>,<相对湿度%>,<故障位>  每 1 s 一行（SHT40）
 *   DATA 故障位：0=正常 1=热电偶开路 2=SPI 无应答 4=帧错位
 *   ENV  故障位：0=正常 1=温度 CRC 错 2=湿度 CRC 错 4=I2C 无应答
 *   以 '#' 开头的行是说明信息，可忽略。
 *
 * 电脑端：仓库根目录 pc_monitor/monitor.py 同时解析这两类行，在一个窗口里
 *         显示镜片温度、环境温湿度、露点与防雾余量。
 *
 * 注意：Uno 通过 USB 连上电脑时会自动复位一次，前 1~2 秒的数据可能不完整，
 *       电脑端程序会忽略这些行。
 */

#include <SPI.h>
#include <Wire.h>

#include "config.h"
#include "max6675.h"
#include "sht40.h"

Max6675 g_thermocouple(MAX_CS_PIN);
Sht40 g_sensor(SHT40_I2C_ADDRESS);

static uint32_t g_lastMaxMs = 0;
static uint32_t g_lastShtMs = 0;

// 最近一次健康的 SHT40 读数（绘图器模式的三列输出用它填空）
static float g_envTempC = 0.0f;
static float g_envRhPct = 0.0f;
static bool g_haveEnv = false;

static void publishMax(const Max6675Reading& r);
static void publishEnv(const Sht40Reading& r);

static float clampRh(float rh) {
    if (rh < 0.0f) {
        return 0.0f;
    }
    if (rh > 100.0f) {
        return 100.0f;
    }
    return rh;
}

void setup() {
    Serial.begin(SERIAL_BAUD);

    g_thermocouple.begin();
    g_sensor.begin();

    Serial.println(F("# SmartDefogGlasses / combined bridge v1.0"));
    Serial.print(F("# MAX6675: CS=D"));
    Serial.print(MAX_CS_PIN);
    Serial.println(F(", SCK=D13, SO=D12"));
    Serial.print(F("# SHT40 @0x"));
    Serial.print(SHT40_I2C_ADDRESS, HEX);

    // 读序列号：读得到说明 I2C 通了，读不到就是接线/供电/地址的问题
    bool ok = false;
    const uint32_t sn = g_sensor.serialNumber(&ok);
    if (ok) {
        Serial.print(F(" sn=0x"));
        Serial.print(sn, HEX);
    } else {
        Serial.print(F(" (no response)"));
    }
    Serial.println();

    Serial.println(F("# DATA,ms,lensTemp_C,faults   faults: 1=open 2=SPI 4=frame"));
    Serial.println(F("# ENV,ms,temp_C,rh_PCT,faults  faults: 1=CRC(T) 2=CRC(H) 4=I2C"));

    g_lastMaxMs = millis();
    g_lastShtMs = g_lastMaxMs;
}

void loop() {
    const uint32_t now = millis();

    // 用无符号减法处理 millis() 溢出
    if ((uint32_t)(now - g_lastMaxMs) >= MAX6675_SAMPLE_PERIOD_MS) {
        g_lastMaxMs = now;
        publishMax(g_thermocouple.read());
    }

    if ((uint32_t)(now - g_lastShtMs) >= SHT40_SAMPLE_PERIOD_MS) {
        g_lastShtMs = now;
        const Sht40Reading r = g_sensor.read();
        if (r.faults == SHT40_FAULT_NONE) {
            g_envTempC = r.temperatureC + ENV_TEMP_OFFSET_C;
            g_envRhPct = clampRh(r.humidityPct + RH_OFFSET_PCT);
            g_haveEnv = true;
        }
        publishEnv(r);
    }
}

static void publishMax(const Max6675Reading& r) {
    const float tempC = r.temperatureC + TEMP_OFFSET_C;

#if SERIAL_FORMAT == SERIAL_FORMAT_PLOTTER
    // 串口绘图器模式：三列纯数字（镜片温度 / 环境温度 / 湿度），250 ms 一行
    Serial.print(tempC, 2);
    Serial.print('\t');
    if (g_haveEnv) {
        Serial.print(g_envTempC, 2);
        Serial.print('\t');
        Serial.println(g_envRhPct, 2);
    } else {
        Serial.println(F("nan\tnan"));
    }
#else
    Serial.print(F("DATA,"));
    Serial.print(millis());
    Serial.print(',');
    Serial.print(tempC, 2);
    Serial.print(',');
    Serial.println(r.faults);
#endif
}

static void publishEnv(const Sht40Reading& r) {
#if SERIAL_FORMAT == SERIAL_FORMAT_PLOTTER
    return; // 绘图器模式下由 publishMax 统一输出三列
#else
    // 故障时温度和湿度输出 0.00，以故障位为准，不要当成真实读数
    const float t = (r.faults == SHT40_FAULT_NONE) ? g_envTempC : 0.0f;
    const float rh = (r.faults == SHT40_FAULT_NONE) ? g_envRhPct : 0.0f;
    Serial.print(F("ENV,"));
    Serial.print(millis());
    Serial.print(',');
    Serial.print(t, 2);
    Serial.print(',');
    Serial.print(rh, 2);
    Serial.print(',');
    Serial.println(r.faults);
#endif
}
