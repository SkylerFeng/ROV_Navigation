# 硬件定位调研阅读范围

详细建议见[硬件路线报告](../../hardware_localization_review_20261201.md)。所有判断为2026-12-01访问时状态，没有安装、运行或水下传感器验证。原始下载及HTTP响应在 `logs/hardware_localization_research_20261201/`。

- RTAB-Map：读官方文档、节点角色、地图定位和参数/ICP源码片段；JFR论文仅书目与官网核对，不宣称阅读全文。
- ORB-SLAM3：核对IMU_RGBD和真实RGBD-Inertial例程，不能忽略深度信息，也不承诺ROS2适配已完成。
- BRUCE/sonar-SLAM：有真实ICP与位姿图源码，但默认DVL+IMU初值、固定深度3DoF。用户只提声呐，不推定有DVL。
- RUSSO：读原论文的成像声呐丢失俯仰角模型和实验；官方仓库只有coming-soon README。
- 厂商单束/机械扫描页仅解释类型差异，不是用户设备确认。相机深度原理、水下有效性和声呐类型仍待型号确定。
- 未采用检索中无关的空中声呐系统，未把网络搜索列表当实测证据。
