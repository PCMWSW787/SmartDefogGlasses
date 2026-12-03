# SmartDefogGlasses_MAX6675 —— 单路 MAX6675 固件（Arduino Uno）

只要镜片温度时用这一套：

- **MAX6675**（K 型热电偶，测镜片温度）：硬件 SPI，SCK=D13、SO=D12、CS=D10
- 每 250 ms 输出一行 `DATA,<板载毫秒>,<镜片温度℃>,<故障位>`（115200 8N1）
- 不需要 SHT40；电脑端环境温湿度那一栏保持“等待 SHT40 数据…”

接线、烧录、校准、协议和排障都写在仓库根目录 README.md；需要改的参数（CS 引脚、采样周期、
波特率、校准偏移、输出格式）都在同目录 `config.h`。

要同时测环境温湿度，用 `SmartDefogGlasses_Combined`（一块 Uno 接两个传感器）。
