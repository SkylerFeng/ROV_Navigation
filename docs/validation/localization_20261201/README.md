# 2026-12-01 传感器定位仿真评估

[模块说明与运行方式](../../localization_20261201.md)。本批使用 Highbay/OceanSim、原部件水动力和水流，米制深度主要为理想渲染 range；原始 IMU 带固定偏置和白噪声，不使用真值 orientation。二维 FLS 约束只诊断，未参与导航位姿。运行模式是 rule，未调用 Flash/Plus；不与 11 月 27 日模型对照或三场新挑战混合。

## 最终实时闭环

以下两场使用估计 odom、估计相机位姿及估计位姿变换后的世界点云，运行时定位节点无真值输入。起点来自配置的已知投放位置，是明确的启动先验。**在线误差不做任何轨迹对齐或尺度拟合**，根据同时间戳真值离线计算。

| 运行 | 目标 | 任务时间 | 物理路径 | 全程导航位置 RMSE / 最大 | 姿态 RMSE | 初始化后最大间隔 | 运行时 / 离线 / 接触 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [final_pipe07](runs/final_pipe07/navigation_localization_audit.json) | 黄管 | 18.40 s | 0.433 m | 2.43 / 2.64 cm | 0.91° | 0.40 s | 停靠 / 通过 / 零报告 |
| [final_box09](runs/final_box09/navigation_localization_audit.json) | 重新布置的黄箱 | 60.10 s | 2.386 m | 4.48 / 8.43 cm | 0.93° | 0.20 s | 停靠 / 通过 / 零报告 |

两场初始化约 1.2 s。黄箱先扫描、探索、再扫描、接近，非预设目标坐标。独立审核：[黄管](runs/final_pipe07/audit/audit.json)、[黄箱](runs/final_box09/audit/audit.json)。此前黄箱两个迭代闭环 [closedloop_box05](runs/closedloop_box05/audit/audit.json)、[closedloop_box06](runs/closedloop_box06/audit/audit.json) 也完成，实际路径 2.37/2.44 m；参数/接口曾变动，不作为同版本重复成功率估计。黄管较短，不能作为长距离导航证据。

离线审核保留历史门限（无接触报告、目标表面停靠范围、身份等）。已改为使用 `sim/run.json` 的独立物理轨迹判终点，不能拿导航自身估计位置证明定位准确。这里“离线通过”不等于逐项更严格的新物理保持审核。黄箱所有匹配类别检测的表面误差 P95 仍高达约 2.94 m，说明早期误检/类别混淆仍存在；终端确认通过不代表全程检测准确，该问题未在定位任务中修改。

## 回放、地图与扰动

回放采用首个有效位姿的 SE(3) 对齐（固定单位、不拟合尺度），与上表无对齐在线指标分开。预设门限：位置 RMSE < 0.15 m、最大 < 0.30 m、姿态 RMSE < 5°、有效帧 > 95%、最大空档 < 0.60 s。

| 运行 | 场景 / 用途 | RMSE / 最大误差 | 有效帧 | 判定 |
| --- | --- | --- | --- | --- |
| [complexity25](runs/complexity25/evaluation.json) | 1.62 m 前进＋转向 | 5.27 / 16.07 cm | 99.37% | 通过 |
| [complexity_sweep29](runs/complexity_sweep29/evaluation.json) | 1.18 m 侧移扫描 | 0.79 / 1.48 cm | 99.50% | 通过 |
| [complexity_reverse30](runs/complexity_reverse30/evaluation.json) | 1.72 m 往返 | 0.71 / 1.19 cm | 98.91% | 通过 |
| [complexity_yaw28](runs/complexity_yaw28/evaluation.json) | 0.55 m 位移、大角度原地扫描 | 0.57 / 1.16 cm | 99.65% | 通过 |
| [final_box36](runs/final_box36/evaluation.json) | 黄箱闭环传感器回放 | 1.01 / 2.23 cm | 99.68% | 通过；0.7 倍速回放，不能据此报告实时吞吐 |
| [final_noise34](runs/final_noise34/evaluation.json) | 深度噪声 σ=0.01+0.002z² m，另随机缺失 15% | 8.79 / 21.32 cm | 96.23% | 通过，最大空档 0.40 s |
| [depth_map32](runs/depth_map32/map_evaluation.json) | 从已建数据库重新启动、已知同一初始位姿 | 5.38 / 16.05 cm | 99.37% | 通过；同一录制回放，不是跨天/变视角泛化 |
| [depth_blackout35](runs/depth_blackout35/evaluation.json) | 连续 5 s 无图像/深度 | 28.47 / 47.76 cm | 83.65% | 失败，最大空档 5.20 s |

这些轨迹用于迭代选参，不是冻结测试集。纯 ICP 完全丢失深度后仍会漂移，默认导航桥接器在持续失锁后锁存停机，需重新初始化；此版本不支持安全自动续接。地图未知起点试验 [map_clean08](runs/map_clean08/map_evaluation.json) 初始误匹配导致全局 RMSE 59 cm、最大 1.44 m；已有起点先验不能被写成任意位置重定位。

![四种轨迹](trajectories.png)

![扰动与失效](errors.png)

## 对照和失败保留

- 原始暗图 RGB-D 对照 [rgbdi01](runs/rgbdi01/evaluation.json) 大量丢失；早期 `probe02` 的尾部真值未及时 flush，覆盖率口径不完整，仅作开发诊断。之后 `probe03`、sweep、reverse 均逐帧 flush 并关闭记录文件。
- 增强后 RGB-D 特征/光流的前进误差显著不同；[roi_flow03](runs/roi_flow03/evaluation.json) 3.35 cm，[noimu04](runs/noimu04/evaluation.json) 3.60 cm。单条比较不证明普遍收益。大角度实时闭环 `closedloop03` 在约 35–36 s 产生米级跳变，门限拒绝，未完成任务；随后离线 F2M 变体仍有 0.43–0.49 m RMSE。
- `enhance_icp01`、`yaw_icp14`、`yaw_depth15` 名称沿用开发试验命名，但 RGB-D 节点日志明确**忽略了 Reg/Strategy=1/2**，不得作为启用 ICP 的有效消融。独立 `icp_odometry` 从 `yaw_icp_backend17` 开始才实际使用深度 ICP。
- 深度 ICP 默认外推/退化策略在前进转向片段发生漂移：[depth_forward19](runs/depth_forward19/evaluation.json) 41 cm RMSE。关闭速度外推并调整复杂度策略后 `complexity25` 通过；两项联合作用，未做完全因果分离。
- 点到点 ICP [point_yaw23](runs/point_yaw23/evaluation.json) 严重失败；混合视觉初值 [hybrid_yaw27](runs/hybrid_yaw27/evaluation.json) 在视觉错误时失锁，未采用默认。保留双算法并不自动提高鲁棒性。
- `map_localization05` 和 `sweep_rgbdi06` 误用相同 ROS 域并发，出现重复时间戳/多发布者污染，已标记无效。后续用独立域＋运行锁；审核器拒绝重复或倒序位姿。
- `closedloop01`（启动脚本 nounset）、`closedloop02`（隔离工作区未接入原 ONNX 环境）、`depth_forward18`（开发中 Python 缩进错误）是基础设施失败，均保留日志，不算导航定位结果。
- `final_box08` 中安全锁存把短暂丢帧＋计算延迟当成永久失锁，37 s 后停止，人工终止；已区分采样/到达时间修正，`final_box09` 正常完成。真正超过门限的传感器空档仍需停机。

## 声呐评估与边界

[前进相对约束](runs/gauge10/sonar_evaluation.json)：49/155 通过门限，平移相对误差 RMSE 1.04 cm、yaw 0.23°；[侧移扫描](runs/sweep_clean07/sonar_evaluation.json)：133/195，1.29 cm、0.38°。这些约束用视觉/深度里程计初始化，相关、局部、平面且拒绝率较高。**不能说声呐融合已完成或提升了最终定位；当前没有这项对照证据。**

二维回波不恢复 elevation。固定高度和近水平检查只是适用条件约束，不能当作真实深度观测。原始 [相机样例](images.jpg)、[大角度扫描样例（仅展示提亮）](yaw_images.jpg) 可辅助理解光学弱纹理和水面反射问题；原因仍需独立消融。

## 检查与归档

6 项定位单元/ROS 集成测试验证坐标、ray range→光轴 Z、声呐已知变换/直线退化、非法位姿拒绝、相机/点云同时间戳及持续失锁后不恢复。语义审核回归新增“自估计成功而物理真值未到达必须失败”的案例。包含定位、语义审核、语义/配置/跟踪/标定在内共 44 项检查通过，Python 编译、shell 语法和 diff 检查通过。

压缩记录、配置和指标在 `runs/`，完整原始 RGB/depth/FLS/IMU、数据库仍在本机隔离工作区 `logs/localization_eval_20261201/`。GitHub 中保留[采集文件 SHA256 清单](capture_inventory.json)、[依赖版本和哈希](dependencies.json)、[归档哈希](manifest.json)。大体积原始图像/SQLite 未上传，不保证仅靠 GitHub 可重放所有实验。早期回放只有配置快照和运行日志，后期还保存源码快照；`sources/` 是最终源码，不能冒充全部早期运行版本。每次实时闭环另有 manifest 记录当时源码哈希。
