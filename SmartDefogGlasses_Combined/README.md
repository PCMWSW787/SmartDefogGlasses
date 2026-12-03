# SmartDefogGlasses_Combined —— MAX6675 + SHT40 合一固件（Arduino Uno）

一块 Uno 同时接两个传感器：

- **MAX6675**（K 型热电偶，测镜片温度）：硬件 SPI，SCK=D13、SO=D12、CS=D10
- **SHT40**（环境温湿度）：硬件 I2C，SDA=A4、SCL=A5、地址 0x44

两路数据经同一条 USB 串口（同一个 COM 口）输出：`DATA,` 行（250 ms）和 `ENV,` 行（1 s）。
电脑端用仓库根目录 `pc_monitor/monitor.py` 在同一个窗口显示两路数据 + 露点 + 防雾余量。

接线、烧录、校准、协议和排障都写在仓库根目录 README.md；需要改的参数（引脚、周期、
波特率、校准偏移、输出格式）都在同目录 `config.h`。
