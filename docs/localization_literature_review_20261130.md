# 水下融合定位的五条候选路线

调研日期：2026-11-30（北京时间）。按用户要求重新选型，不以 FAR-AVIO 为实现依据。重点比较机器人自身定位、实机传感器要求、真实实验、算法代码与 ROS 版本。未安装、编译或运行下述算法，未修改现有导航配置或提交/推送 Git；“论文结果”均为作者实验，“项目建议”未经过本项目实测。

[来源与固定版本](references/localization_literature_20261130/sources.json)记录阅读范围、下载文件哈希与代码提交。论文并非按年份越新越优先，工程匹配度和证据质量更重要。

## 1. 推荐顺序

**工程基线优先 OpenVINS，已有 DVL 时优先评估 MSCKF-DVIO；AQUA-SLAM 作水下全系统对照。**U-VIP-SLAM 用于研究低成本视觉惯性压力融合，SVIn2 用于了解声呐与回环，暂不作为第一移植目标。硬件条件尚未确定，以下为条件推荐。

| 工作 | 传感器与核心方法 | 可获取实现及环境 | 对本项目的定位 |
| --- | --- | --- | --- |
| OpenVINS，ICRA 2020 | 单目/双目＋IMU；滑窗 MSCKF/EKF、FEJ、在线时空标定 | 官方源码，有 ROS 2/Humble 容器和接口 | 最适合先替换真值里程计、建立可检查的估计基线；非水下专用 |
| U-VIP-SLAM，2023 在线/2024 卷期 | 单目＋IMU＋压力；紧耦合优化、压力辅助初始化与回环 | 官方源码，ROS Melodic/Ubuntu 18.04 | 无 DVL 低成本路线的针对性参考；需移植与退化验证 |
| MSCKF-DVIO，IROS 2023 | 单目＋IMU＋DVL＋压力；MSCKF、关键帧选择、DVL 辅助特征深度 | 官方源码，ROS Noetic | 有 DVL 时最值得优先评估的滤波方案，原实验平台为改装 BlueROV2 |
| AQUA-SLAM，T-RO 2025 | 双目＋IMU＋DVL；图优化、外参与波束失准标定、回环 | 官方源码，ROS 1/Noetic 容器 | 水下完整 SLAM 参照，适合使用 Tank 复现对照 |
| SVIn2，IROS 2019，本文读取 arXiv v3 | 双目＋IMU＋声呐＋压力；OKVIS 扩展、初始化、回环和重定位 | 旧源码 ROS 1；继任仓库 ROS 2/Jazzy 分支尚禁用声呐/深度 | 借鉴丢失恢复、长期地图；当前完整多传感器 ROS 2 功能不能默认可用 |

这些方法都估计机器人运动；YOLO 仍负责物体身份。双目稀疏定位点不是完整障碍距离图，DVL 速度也不能替代目标表面测距或前视避障。

## 2. 逐篇分析

### 2.1 OpenVINS: A Research Platform for Visual-Inertial Estimation

- 作者：Patrick Geneva 等；ICRA 2020。[原论文](https://pgeneva.com/downloads/papers/Geneva2020ICRA.pdf) · [官方代码](https://github.com/rpng/open_vins) · [文档](https://docs.openvins.com/)。
- 方法：IMU 传播位置、姿态、速度与偏置；通过跨帧视觉特征形成 MSCKF 约束，并提供可选状态内地标。FEJ 用于维护可观测性一致性，支持相机/IMU 外参、时间偏移和相机参数标定；不是把 YOLO 检测坐标做平滑。
- 证据：论文包含仿真一致性及 EuRoC 等视觉惯性数据上的重复实验、ATE/RPE/NEES；不是水下成功证据。当前官方源码额外包含 ROS 2 支持，不能把 2020 论文实验与后来软件功能混成同一版本。
- 源码核对：`UpdaterMSCKF.cpp` 包含零空间投影、卡方拒绝和 EKF 更新；`ROS2Visualizer.cpp` 发布 `poseimu`、`odomimu` 及协方差；`subscribe.launch.py`、ROS 2 CMake 分支和 `Dockerfile_ros2_22_04` 存在，后者基于 `osrf/ros:humble-desktop`。这是静态可用性核对，没有本机构建测试。
- 对我们的用途：先增加真实 IMU 观测和视觉运动估计，逐步替换 `/rov/odom`、相机位姿的真值来源。现有单相机可以先测试单目惯性模式，若要增强尺度和低激励性能，再增加经标定双目。
- 局限：原版不提供开箱即用的 DVL/压力融合；VIO 会漂移，也不是自带全局回环的完整水下导航。静止初始化、纯转动、低纹理、长时间失明必须测试；水流中“低速指令”不等于真实零速，不能随意启用零速度约束。

**建议：优先作为工程底座，水下能力通过真实数据和仿真另行验证。**

### 2.2 U-VIP-SLAM: Underwater Visual-Inertial-Pressure SLAM for Navigation of Turbid and Dynamic Environments

- 作者：Chinthaka Amarasinghe、Asanga Rathnaweera、Sanjeeva Maithripala。2023-05-27 在线，AJSE 49 卷 3193–3207 页，2024 卷期。[论文全文](https://doi.org/10.1007/s13369-023-07906-6) · [官方代码](https://github.com/chintha/U-VIP-SLAM)。
- 方法：单目、IMU 和压力紧耦合；将异步压力测量前向或后向关联到较近的关键帧，在局部 BA 中加入深度残差，并用 IMU/压力辅助尺度与重力初始化。压力这里是机器人水深，不是画面每个像素到物体的距离。
- 作者实验：AQUALOC Archeological 09 示例中，VIP 初始化约 **45 s**，所比较 VI 初始化 **100 s 以上**。不是所有工况统一需要 45 s。表 1 中 Harbor 07 的 VIP 能输出轨迹而 VI 失败，但 Archaeological 02、04 在 VIP 行仍失败；VIP 在若干共同成功序列的 RMSE 也不低于 VI，不能称全部更优。
- 评价边界：AQUALOC 比较采用相似变换对齐；论文明确该实验不能据此评估真实尺度误差。EuRoC 的压力来自真值 Z 加标准差 0.01 m 的合成噪声，应和真实水压实验分开。
- 源码与部署：仓库有跟踪、优化和压力尺度约束源码；本轮只定向阅读 `Optimizer.cc` 的压力/尺度相关片段，没有逐式验证论文一致性。README 面向 ROS Melodic/Ubuntu 18.04，列出低纹理、纯旋转、初始化无平移、移动物体等失败模式。不能直接接入我们 ROS 2 Humble。
- 对我们最重要的启发：低成本方案也应把压力的时序与约束明确建模，而不是给深度固定一个理想常数；同时必须测初始化和可观测性。**我们当前固定 Z、低速、较多扫描转动，压力变化小，不能指望压力自己恢复水平尺度、航向和 XY 位置。**

**建议：无 DVL 时值得重点阅读；作为工程实现需先离线复现，不能仅凭论文结论直接采用。**

### 2.3 Tightly-coupled Visual-DVL-Inertial Odometry for Robot-based Ice-water Boundary Exploration

- 作者：Lin Zhao、Mingxi Zhou、Brice Loose；IROS 2023。[原论文 v2](https://arxiv.org/abs/2303.17005v2) · [MSCKF-DVIO 官方代码](https://github.com/GSO-soslab/msckf_dvio)。
- 方法：在 MSCKF 中融合单目、IMU、DVL 和压力；按特征数、运动和场景变化选关键帧，处理悬停/小视差退化。DVL 波束距离还用于有条件的特征深度辅助，和 DVL 速度更新是两种观测。
- 作者实验：改装 BlueROV2 在冰下实测，约 **200 m、20 分钟**；表 II 最佳配置报告作者定义的 **X–Y ATE RMSE 1.11 m**。参考轨迹来自 Metashape SfM，并通过 evo 对齐方向和尺度，不能当成独立全局绝对定位精度。文章还说明修正了采集驱动约 10 s 的 IMU–DVL 延迟，强调时间同步的实际影响。
- 与我们相关：文中 VIO 若干配置在悬停运动后很快失败，这正是我们“靠近—停稳—扫描—切段”需要测试的工况。有 DVL 的速度约束比单纯多加图像增强更直接。
- 源码核对：`updateDvl` 有安装外参、杆臂与可选尺度项、创新协方差、马氏/卡方门控及状态更新；`updatePressure` 明确是一维位置约束。README 给出 `sensor_msgs/Imu`、`TwistWithCovarianceStamped`、`FluidPressure`、`PointCloud2`、`Image` 输入和三种运行配置。ROS 为 Noetic，数据集需联系作者，不能默认公开即下。
- 适配风险：DVL 回调含设备特定无效值，测量噪声取配置，不能看到消息名有 covariance 就认定使用了逐帧输入协方差；压力回调采用固定大气压和 Pa→dbar 转换，必须检查水密度、零点和单位。需要完整接口复核后再移植。
- 特征深度辅助边界：原实验 DVL 和相机均朝上、靠近冰面、视场有重叠，插值假设局部表面变化有限；实机若 DVL 朝下、语义相机朝前，不能直接用 DVL 四束距离填前视物体深度，更不能生成整幅障碍图。

**建议：若有 DVL，优先评估这篇及其真实代码；先实现/复现速度和压力融合，再判断波束深度增强是否符合安装几何。**

### 2.4 AQUA-SLAM: Tightly-Coupled Underwater Acoustic-Visual-Inertial SLAM with Sensor Calibration

- 作者：Shida Xu、Kaicheng Zhang、Sen Wang；IEEE T-RO 2025。[原论文](https://arxiv.org/abs/2503.11420v1) · [官方代码](https://github.com/SenseRoboticsLab/AQUA-SLAM)。
- 方法：双目＋IMU＋DVL 图优化，含传感器外参和 DVL 波束失准标定，并区分里程计模式、回环后 SLAM 模式。
- 作者实验：Tank 数据集八段水池序列，AprilTag 只生成评估 GT、不作为算法输入；各段 GT 覆盖不完整，WholeTank Hard 为 **18.97%**。论文表 III 里程计比较的逐序列平均平移 RMSE 约 **0.07–0.52 m**，不能把它说成整个运行每时每刻都在这个范围内。另有北海风机基础巡检；海上没有独立 GT，使用 COLMAP SfM 轨迹和重建作参考。
- 代码现状：有算法源码、ROS 接口、容器和 Tank 示例，README 面向 ROS 1 Noetic。读取的接口包含 Water Linked A50 自定义 DVL 消息，所以要转换硬件协议；README 公开说明长序列可能因多线程随机崩溃。可获取代码不等于已经在我们机器上运行稳定。
- 对我们用途：作为双目＋DVL 全系统对照，检验局部连续位姿与回环地图。若回环引起位置修正，要同步修正目标记忆与地图，并通过 map/odom 关系维持控制连续性，不能直接将跳变坐标注入当前跟踪器。

**建议：适合作为水下基准和后续完整 SLAM 对照；工程量高于先接一个 VIO 基线。**

### 2.5 SVIn2: An Underwater SLAM System using Sonar, Visual, Inertial, and Depth Sensor

- 作者：Sharmin Rahman、Alberto Quattrini Li、Ioannis Rekleitis；IROS 2019，本文读取 arXiv v3。[论文](https://arxiv.org/abs/1810.03200v3) · [旧代码](https://github.com/sharminrahman/SVIn2) · [继任项目 SVIn](https://github.com/AutonomousFieldRoboticsLab/SVIn)。这里分析的是上述会议论文版本，不混称已经读取全部后续期刊扩展。
- 方法：OKVIS 上的双目/IMU、声呐距离与压力深度紧耦合，加入尺度初始化、图像预处理、回环和重定位。**声呐距离与 DVL 速度是不同传感器观测。**
- 证据：论文含 EuRoC 定量对照，以及沉水巴士、洞穴和水下墓地等真实水下运行；原文明确这些水下场景没有精确 GT，主要做定性轨迹/回环验证。不能将 EuRoC 数字当作水下定位精度。
- 当前软件边界：旧仓库已停止维护。继任仓库主分支使用 ROS 2，README 测试环境为 Ubuntu 24.04/Jazzy，并明确 **声呐和深度模式尚不可用、默认禁用**。有 ROS 2 并不意味着论文所有融合功能都能用于我们 Humble。
- 对我们用途：研究目标暂时不可见后如何保留运动连续性、恢复定位和回环。但单束/扫描声呐观测也不是自然与每个 RGB 像素对齐；若要用声呐补前视障碍，还需自己的标定和数据关联。

**建议：作为声呐和恢复机制文献，当前不作为最短落地路线。**

## 3. 两套真实水下数据应如何用

| 数据 | 输入 | 能验证什么 | 评价限制 |
| --- | --- | --- | --- |
| [AQUALOC，IJRR 2019](https://arxiv.org/abs/1910.14532v1)，[下载主页](https://www.lirmm.fr/aqualoc/) | 单目灰度、MEMS IMU、压力，17 序列，港口与 270/380 m 考古现场 | 无 DVL 方案、低激励初始化、视觉退化 | 参考为 COLMAP 离线 SfM，数据集论文说明利用压力缩放；非独立完美 GT，评估压力融合时尤其不能宣称独立验证全部尺度误差 |
| [Tank Dataset](https://senseroboticslab.github.io/underwater-tank-dataset/) | 双目、IMU、DVL、压力、AprilTag 参考位姿 | 水池中的有/无 DVL 和视觉失效对照 | 按有效 GT 时刻评估并报告覆盖率；标签只用于评估，不能当估计器输入；数据集许可限制须按原页处理 |

本轮仅下载论文和读取主页，没有下载大型 bag、执行远程安装命令或联系作者。

## 4. 对我们下一步的具体建议

### 无 DVL 或硬件尚未确定

先用 **OpenVINS 单目/双目＋IMU** 建立可检查的状态估计接口，U-VIP-SLAM 作为压力建模和初始化参考。压力约束可在选定估计器内实现，或采用明确处理相关性的外部估计结构；不要将已用 IMU 的 VIO 位姿和同一 IMU 简单重复输入外层 EKF，再假装是独立观测。

重点先验证三件事：实际相机/IMU 时序与外参、低激励初始化是否成功、短时失明后的漂移和恢复。固定高度下压力只给一维信息，不应依赖它单独解决水平漂移。双目可提供几何尺度但仍受水下纹理、浑浊和折射标定影响。

### 确定具有 DVL

先复现 **MSCKF-DVIO** 或其基础速度/压力融合配置，用 **AQUA-SLAM＋Tank** 作对照。短期优先已知安装外参、可靠数据时间戳和正确底跟踪速度；待基线可靠后再考虑外参在线估计及 DVL 深度增强。水跟踪速度相对于水体，不能在有海流时直接当作底跟踪的地面速度。

### 接回当前语义连续导航

1. 保留真值作为单独审核流；替换导航中机器人位姿、相机位姿和点云世界变换的所有真值输入，不能只替换 `/rov/odom`。
2. 估计坐标、人工边界、池体先验、区域提示必须一致配准。真值坐标静态先验不能暗中修正未配准的估计地图。
3. 固定同一个跨池 A→B→C 任务，对比真值上限、基础估计、带相应额外传感器的估计；先开环回放，确认正常后再闭环。真实传感器方案与“真值位置加噪声”的敏感性实验分开。
4. 定位指标用 ATE/RPE、水平/深度/航向误差、失效时长、频率与延迟；有可靠 GT 时检查协方差一致性。导航仍并列报告逐段停靠、严格零报告审核、正分离零冲量接近和实际冲量接触。
5. 当前阶段不必研发新的定位算法：先证明接入真实估计后任务仍能工作，再根据失败证据决定研究点是否在感知、定位或导航。回环稀疏地图和 DVL 均不能自动代替前视障碍测距。

**若现在只选两篇精读：先读 OpenVINS 了解可复用估计底座，再按有无 DVL 选择 MSCKF-DVIO 或 U-VIP-SLAM。**这比同时移植五个系统更容易形成可靠的项目增量。

补充检索到 Hu 等 2022 年 RA-L《Tightly-Coupled Visual-Inertial-Pressure Fusion Using Forward and Backward IMU Preintegration》，DOI [10.1109/LRA.2022.3177847](https://doi.org/10.1109/LRA.2022.3177847)。本轮仅核对书目信息，未获得并阅读全文，不纳入以上五篇机制或结果比较。
