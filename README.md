# 智能除雾眼镜 · 双传感器采集与电脑显示（MAX6675 + SHT40）

一块 Arduino Uno 同时接 **MAX6675**（K 型热电偶，测镜片温度）和 **SHT40**（测环境温湿度）。两路数据走**同一条 USB 串口**（同一个 COM 口）发到电脑，`pc_monitor/monitor.py` 在**同一个窗口**里显示：

- 镜片温度：大字号 + 最近 2 分钟曲线
- 环境温度 / 相对湿度
- 露点与防雾余量（镜片温度 − 露点），这是“会不会起雾”的直接判据

```
SmartDefogGlasses/
├─ SmartDefogGlasses_Combined/               推荐固件：一块 Uno 同时采集两路
│  ├─ SmartDefogGlasses_Combined.ino         主程序：250 ms 读 MAX6675 + 1 s 读 SHT40
│  ├─ config.h                               接线、采样周期、波特率、校准偏移（改这里）
│  ├─ max6675.h / max6675.cpp                热电偶驱动（硬件 SPI，不依赖第三方库）
│  ├─ sht40.h / sht40.cpp                    温湿度驱动（硬件 I2C，不依赖第三方库）
│  └─ README.md
├─ SmartDefogGlasses_MAX6675/                单 MAX6675 版（只要镜片温度时用）
├─ SmartDefogGlasses_SHT40/                  单 SHT40 版（只要环境温湿度时用）
├─ diagnostics/
│  └─ Max6675_RawDump/Max6675_RawDump.ino    原始数据诊断（怀疑读数不对时用）
├─ pc_monitor/                               电脑端
│  ├─ monitor.py                             窗口程序：两路数据 + 露点 + 实时曲线
│  ├─ run.bat                                双击运行（自动补装 pyserial）
│  └─ requirements.txt                       只依赖 pyserial
└─ README.md                                 本文件
```

三个固件目录各自带一份驱动文件，这是 Arduino IDE 的要求（.ino 只能引用同目录的 .h/.cpp）。

---

## 1. 接线（一块 Uno 全接上）

| 模块 | 引脚 | 接 Uno | 说明 |
| --- | --- | --- | --- |
| MAX6675 | VCC | **5V** | 3.0~5.5 V 器件，逻辑 5 V 兼容，不需要电平转换 |
| MAX6675 | GND | GND | |
| MAX6675 | SCK | **D13** | 硬件 SPI 时钟 |
| MAX6675 | SO（或 DO） | **D12** | 数据输出（MISO） |
| MAX6675 | CS（或 SS） | **D10** | 可改，见固件 `config.h` 的 `MAX_CS_PIN` |
| SHT40 | VIN / VCC | **5V** | 仅限板上带稳压器的模块；裸芯片只能接 3V3（见 `SmartDefogGlasses_SHT40/README.md`） |
| SHT40 | GND | GND | |
| SHT40 | SDA | **A4** | Uno 硬件 I2C 数据线 |
| SHT40 | SCL | **A5** | Uno 硬件 I2C 时钟线 |

SPI 和 I2C 是两套独立总线，互不冲突。只接一路也能跑：固件和电脑端都按“收到哪路显示哪路”工作。

热电偶两根线接模块的 **T+ / T−**：K 型一般是 **红 = +、蓝或白 = −**。接反了不是没读数，而是温度会随环境“反着走”（越热越读低）。

接线尽量短（< 20 cm）；补偿导线是双绞的，别和加热丝的电源线捆在一起走。SHT40 的上拉电阻：带稳压器的成品模块板载 10 kΩ，直接用；裸芯片要在 SDA、SCL 上各加一个 4.7 kΩ~10 kΩ 到 3.3 V。

## 2. 烧录固件

1. 打开 Arduino IDE 2.x，开发板选 **Arduino Uno**，端口选对应的 COMx。
2. 打开 `SmartDefogGlasses_Combined/SmartDefogGlasses_Combined.ino`，点“上传”。
   **不需要安装任何第三方库**（只用了自带的 `SPI` 和 `Wire`）。
3. 只要其中一路时：烧 `SmartDefogGlasses_MAX6675/` 或 `SmartDefogGlasses_SHT40/` 里的 .ino，接线只接那一路。

上传后打开串口监视器（115200）会看到：

```
# SmartDefogGlasses / combined bridge v1.0
# MAX6675: CS=D10, SCK=D13, SO=D12
# SHT40 @0x44 sn=0x2E8022...
# DATA,ms,lensTemp_C,faults   faults: 1=open 2=SPI 4=frame
# ENV,ms,temp_C,rh_PCT,faults  faults: 1=CRC(T) 2=CRC(H) 4=I2C
DATA,12345,36.25,0
ENV,12360,26.43,48.71,0
```

`sn=0x...` 有值说明 SHT40 的 I2C 通信正常；显示 `(no response)` 说明芯片没应答，先查接线和供电。

## 3. 电脑端显示

需要 Python 3.9 以上（自带 tkinter）。第一次运行时 `run.bat` 会自动安装 `pyserial`。

- **双击 `pc_monitor/run.bat`**
- 或命令行：`cd pc_monitor` → `py monitor.py`

打开后：

1. 串口下拉框会自动选中描述里带 Arduino/CH340 的串口（没有的话点“刷新”）；
2. 点“连接”；
3. 没接硬件时，选列表最后的 **“演示模式（无需硬件）”** 可以先看界面效果（两路数据 + 周期性故障都是模拟的）。

窗口里能看到：

- **镜片温度**：大字号；MAX6675 开路/SPI/帧错位时数字变红并写明原因；
- **环境温度 / 相对湿度**：SHT40 的 CRC/I2C 故障单独显示，不影响镜片温度这一路；
- **露点与防雾余量**：余量 ≥ 2 ℃ 绿色“安全”，0~2 ℃ 黄色“接近露点”，< 0 ℃ 红色“有起雾风险”；
- **曲线**：最近 2 分钟，蓝 = 镜片温度、琥珀 = 环境温度（左轴 ℃）、绿 = 湿度（右轴 %）；故障处曲线断开；
- 45 ℃ 虚线是项目设定的镜片限温参考。

其他用法：

```bat
py monitor.py --port COM3          :: 直接连指定串口
py monitor.py --cli --port COM3    :: 不开窗口，只在终端打印
py monitor.py --demo               :: 演示数据
py monitor.py --selftest           :: 只跑解析逻辑自检
```

## 4. 串口协议（想自己写上位机时用）

115200 8N1，一行一条，`\r\n` 结尾：

```
DATA,<板载毫秒>,<镜片温度℃>,<故障位>              MAX6675，250 ms 一行
ENV,<板载毫秒>,<环境温度℃>,<相对湿度%>,<故障位>    SHT40，1 s 一行
```

- `#` 开头的行是说明信息，可以忽略；芯片没插好 / Uno 复位时可能出现乱码行，也忽略。
- `DATA` 故障位：`0` 正常、`1` 热电偶开路、`2` SPI 读不到数据、`4` 帧错位（D15 应为 0）。温度分辨率 0.25 ℃，量程 0~1023.75 ℃。
- `ENV` 故障位：`0` 正常、`1` 温度字 CRC 错、`2` 湿度字 CRC 错、`4` I2C 无应答。故障时该行温度/湿度输出 `0.00`，以故障位为准。
- 两类行的故障位含义不同，靠行首标签（`DATA` / `ENV`）区分。

只想用 Arduino IDE 的“串口绘图器”看曲线：把固件 `config.h` 里的 `SERIAL_FORMAT` 改成 `SERIAL_FORMAT_PLOTTER` 重新上传，绘图器直接画出三列：镜片温度 / 环境温度 / 湿度。

## 5. 校准

**MAX6675**（镜片温度）：冷端补偿在芯片内部，个体误差常见 ±1~2 ℃，只能整体加偏移。

1. 热电偶尖端放进冰水混合物（有冰有水的糊状，0 ℃），搅拌 1 分钟；
2. 看电脑端读数，比如显示 `1.75 ℃`，把这个差值填进固件 `config.h`：

   ```cpp
   #define TEMP_OFFSET_C -1.75f
   ```

3. 重新上传，再测冰水应接近 0 ℃。沸水可做第二点（当地气压下约 99.7 ℃）。

**SHT40**（环境温湿度）：个体误差通常 ±0.2 ℃ / ±1.8 %RH，需要时把 `ENV_TEMP_OFFSET_C`、`RH_OFFSET_PCT` 填进同一个 `config.h`。

## 6. 露点与防雾逻辑

界面上的“露点”和“防雾余量”由电脑端用 Magnus 公式实时计算（固件保持只做采集）：

```cpp
// T: 环境温度 ℃, RH: 相对湿度 %
float dewPoint(float T, float RH) {
  const float a = 17.27f, b = 237.7f;
  float gamma = (a * T) / (b + T) + log(RH / 100.0f);
  return (b * gamma) / (a - gamma);
}
```

判据：`镜片温度 − 露点 < 2 ℃` 就有起雾风险，应开启加热，到 45 ℃ 硬件限温为止。这个项目当前只做“采集 + 显示 + 判据提示”，加热控制是下一步。

## 7. 常见问题

| 现象 | 原因 / 处理 |
| --- | --- |
| 镜片温度一直显示“读不到芯片” | CS/SCK/SO 接错、模块没供电、杜邦线太长；先确认 `config.h` 的 `MAX_CS_PIN` 与实际一致 |
| 镜片温度显示“热电偶开路” | 热电偶没拧紧、断线；把 T+ 和 T− 短接一下，故障消失说明是热电偶本身的问题 |
| 镜片温度一直是 0 / 1023.75 | 模块没完成转换（供电不良）或 T+/T− 短路；换模块试 |
| 室温下镜片读数偏高 1~3 ℃ | MAX6675 冷端补偿误差 + 模块自热，属正常范围；按第 5 节做冰水校准 |
| 镜片读数跳动大 | 加热丝电流干扰：热电偶线双绞并远离电源线，模块 VCC 对 GND 加 0.1 µF，PWM 加热时在关断期间采样 |
| 镜片读数约为实际值的 2 倍 | 大概率不是 MAX6675（例如 MAX31855 按 16 位读、或位偏移），跑 `diagnostics/Max6675_RawDump` 看原始帧 |
| 环境一直“I2C 无应答”，`sn` 读不到 | 供电没接、SDA/SCL 接反、模块地址不是 0x44（改 `config.h` 的 `SHT40_I2C_ADDRESS`） |
| 环境“I2C 无应答”，但接线看起来对 | 用了裸芯片却没加上拉电阻；或接的是 3V3 而 SDA/SCL 被 5 V 上拉，需要电平转换 |
| 环境读数偶发 CRC 错 | 杜邦线太长/接触不良；给模块 VCC 与 GND 之间加 0.1 µF 电容 |
| 环境温度比实际高 1~3 ℃ | SHT40 自热：加大采样周期，别贴发热器件，让外壳留通风 |
| 湿度长期停在 100 % | 传感器窗口结露或被胶/漆堵住；SHT40 的湿度敏感区不能覆盖任何涂层 |
| 串口打不开（拒绝访问） | Arduino 串口监视器还开着，先关掉再点“连接” |
| 刚连上时前 1 秒数据乱 | Uno 打开串口会自动复位，程序会过滤掉这些无效行 |

## 8. 验证情况

- `py pc_monitor/monitor.py --selftest` 通过：`DATA`/`ENV` 两类行解析、5 列旧格式兼容、坏行与超量程过滤、露点计算、演示数据源连续出数（镜片 + 环境两路都有）。
- 演示模式下窗口已实际运行验证：两路曲线、统计、露点/防雾余量、故障提示显示正常。
- **还没在真实硬件上验证**：开发机没连 Uno，Arduino 代码也还没编译上传过，第一次上电请按第 7 节排查。
- Arduino 代码按 Uno（ATmega328P）编写，只用 `SPI`、`Wire` 和 `Serial`，不依赖第三方库。
