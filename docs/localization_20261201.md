# RGB-D、IMU 与二维声呐定位模块

2026-12-01。现有硬件信息：锐尔威视 USBcamera（具体产品编号、深度原理、内置 IMU 驱动尚未核实），声呐型号未知。按用户授权先用 Isaac/OceanSim 构建并评估，满足仿真门限后提交到 main。这里的实测均为仿真实测，不代表实机水下标定或性能。

## 选择和实际实现

采用 **RTAB-Map 的深度点云局部 ICP 里程计＋IMU 姿态初值＋RGB-D 地图管理/定位**。点云来自相机的米制深度，不需要激光雷达。原始陀螺和比力经过 Madgwick 估计重力方向，初始 yaw 设零（坐标自由度，不是绝对航向），为配准提供旋转初值。此版本没有惯性紧耦合、IMU 平移预积分、DVL 或压力计。

图像增强＋光流 RGB-D 里程计作为对照保留。它在短距离前进回放较好，但大角度扫描会错误估计平移。纯点到点 ICP 也失败。最终默认使用点到面 ICP，关闭上一帧速度外推，并以独立配置管理几何退化门限。参数是当前仿真场景的经验配置，不能据此认为真实水下几何退化已解决。

OceanSim 原生 `ImagingSonarSensor` 生成二维前视距离—方位强度图，使用其聚合后的强度，不读取生成器内部世界点、物体身份和俯仰角。回波峰值提取＋带视觉/深度里程计初值的 SE(2) ICP 提供实验性相对约束与质量诊断；只在近水平/近固定高度下评估。**声呐约束尚未融合进导航位姿，也未证明能在光学失效时接管。**低质量回波应拒绝，不制造不存在的三维信息。实机型号明确后要重设视角、时间、外参及观测模型。

依据：[RTAB-Map ROS 2](https://github.com/introlab/rtabmap_ros/tree/ros2)、[RTAB-Map](https://github.com/introlab/rtabmap)、[Madgwick ROS 2](https://github.com/CCNYRoboticsLab/imu_tools/tree/humble)、[OceanSim](https://github.com/umfieldrobotics/OceanSim)。此前调研在原实验工作区的 `docs/hardware_localization_review_20261201.md`，未将实验分支整体合入 main。

## 数据流与真值边界

```mermaid
flowchart LR
  D[相机 RGB / ray range / 内参] --> P[增强 / range 转光轴 Z / 光学点云]
  I[原始 IMU] --> M[Madgwick + 初始 yaw 置零]
  P --> O[RTAB-Map ICP 局部里程计]
  M --> O
  P --> R[RTAB-Map 视觉地图管理 / 已知初值定位]
  O --> R
  O --> G[有效性和跳变门限]
  R --> G
  G --> N[导航 odom / 同时刻相机位姿 / 世界点云]
  S[OceanSim 二维 FLS] --> Q[平面 ICP + 质量诊断]
  O --> Q
  T[仿真真值] --> E[独立离线审核]
```

`--estimated-localization` 同时禁用仿真导航真值 odom、世界点云、相机位姿及 world→base TF。真值移至 `/evaluation/truth/odom` 和独立 `truth.jsonl`，运行时定位节点无该订阅。`map→odom→base_link→front_camera` 保留局部连续坐标与地图修正层。导航适配器以用户已知投放位姿将 map 配准到现有 world；这项启动先验不等于自动全局定位。实际部署必须标定投放位姿/地图/区域先验，不可套用仿真起点。

导航世界点云和相机位姿使用**同一帧深度、同一帧估计位姿**，按时间戳缓存后发布，不沿用真值或最近一帧错配。EGO/tracker 历史接口要求世界坐标线速度，适配器显式转换；实机驱动仍需处理 ENU/NED、FLU/FRD。原导航局部占据图在 world 中维护，全局大跳变会使其失配，因此桥接器锁存停机，要求重启/重建；尚未实现运行中无缝地图重定位。

丢失/高协方差/非有限值/不合理运动不发布导航位姿；启动需连续有效帧。持续超时或大地图跳变后锁存故障，禁止自动恢复控制。tracker 原有 odom 超时保护负责零速度指令；海流下停止指令不意味着物理位置绝对静止。长时间失去深度后恢复失败是已知限制，不能由零冲量报告或某段低误差掩盖。

## 运行

系统有依赖时使用 `sudo apt install ros-humble-rtabmap-odom ros-humble-rtabmap-slam ros-humble-rtabmap-sync ros-humble-rtabmap-util ros-humble-imu-filter-madgwick`。本机无免密 sudo，实际使用仓库内忽略目录的用户级解包，不修改系统包：

```bash
python3 scripts/install_localization_deps.py
source /opt/ros/humble/setup.bash
source scripts/localization_env.sh
bash scripts/start_localization.sh bridge:=true initial_x:=-2 initial_y:=0 initial_z:=1
```

另一个相同 ROS_DOMAIN_ID 的终端启动仿真时加 `--estimated-localization --localization-sensors`。不要同时启动真值 odom 模式。需要真实相机时，桥接输入为对齐 RGB8、32FC1 **ray range**、内参、原始 FLU IMU；常见硬件深度是光轴 Z 或 uint16 毫米，必须先适配，不能直接改名。当前外参是仿真安装值，不是实机标定。

推荐可复现实验入口：

```bash
source /opt/ros/humble/setup.bash
source scripts/localization_env.sh
python3 scripts/run_semantic_trial.py --estimated-localization --policy rule \
  --domain 196 --wall-limit 420 --output logs/my_new_localization_trial
python3 scripts/analyze_semantic_trial.py logs/my_new_localization_trial \
  --output logs/my_new_localization_trial/audit
python3 scripts/localization_navigation_audit.py logs/my_new_localization_trial
```

参数快照在每次运行 `config/localization.json`。默认：[depth_icp.json](../config/localization/depth_icp.json)；对照：[rgbd_visual.json](../config/localization/rgbd_visual.json)。旧导航默认仍保留历史真值基线，必须显式启用新模式，防止已有基线不可比。

传感器回放不读真值：`scripts/run_localization_replay.py CAPTURE OUTPUT --config config/localization/depth_icp.json --enhance --domain UNIQUE`。地图定位加 `--database PREBUILT.db --known-map-start`（已知同一投放位姿），不设置此参数的未知起点全局重定位曾出现错误匹配。`scripts/evaluate_localization.py CAPTURE OUTPUT --map` 单独审核地图位姿。局部 ATE 只首帧 SE(3) 对齐、无尺度拟合；在线导航审核完全不做拟合。

## 当前评估范围

详见[原始指标、图与失败索引](validation/localization_20261201/README.md)。四种轨迹的参数优化记录不能作为独立成功率估计。深度主要为渲染理想距离；加噪只覆盖一种简化噪声和随机缺失，不模拟真实舱窗折射、主动红外吸收、多径等。原始 IMU 加入固定偏置与白噪声，非实机噪声辨识；传感器配置 60 Hz，当前主循环实际发布/记录约 30 Hz，不以配置频率冒充采集频率；FLS 是 OceanSim 简化渲染，没有真实声学多径。

传感器生成器中隔离修正了 OceanSim 声呐显示 kernel 的 `width-j` 越界为 `width-1-j`；估计器消费未翻转的浮点强度图。未修改上游安装目录。创建 Isaac IMU 后必须重置物理初始化，避免零 IMU；不使用模拟器输出的真值 orientation。

目前是受限水池仿真定位基线：下一步需真实相机产品编号、深度水下有效性与同步标定，再开展不同布局/更长路线、浑浊/反光、地图变化及声呐融合。不能宣称完整六自由度声学惯性 SLAM 或 sim-to-real 定位已完成。
