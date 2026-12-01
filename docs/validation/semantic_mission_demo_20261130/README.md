# 连续多段导航清晰演示（2026-11-30）

本次重新运行并录制 **黄色管子 → 黄色方块 → 返回黄色管子**。同一次 Isaac 仿真，真实 qwen3.8-flash 高层决策，三个阶段均完成停靠并通过严格离线审核。分支为 `experiment/semantic-multistage-20261129`，本轮录制修改尚未提交或推送。

## 视频

- [2 倍速 1080p 演示](mission_demo_2x_1080p.mp4)：适合组会，约 1 分 29 秒。
- [完整 1 倍速 1080p 演示](mission_demo_1x_1080p.mp4)：约 2 分 47 秒。
- [预览图](preview.jpg)、[结果卡](result_card.png)、[轨迹图](mission_trajectory.png)。
- [视频章节时间表](video_chapters.csv)：2 倍速版约 00:50 切到黄箱、01:10 切到返回黄管。

![画面预览](preview.jpg)

左侧为固定俯视场景及各段实测轨迹，右侧为机载检测输入与其同帧检测，上方显示任务进度。视频倍率相对于**仿真时间**，不是实际 API/渲染墙钟；保留所有录制时间段，无删除失败/恢复片段。片头保留 3 秒、结尾结果卡 7 秒。源码输出 H.264、1920×1080、15 fps，原始采集约 5 Hz，通过重复帧编码，没有插帧生成运动。机载相机原生 640×360，俯视原生 1280×720；1080p 是合成画布分辨率。

俯视画面仅在后期作 gamma=0.62 提亮，叠加离线目标标签和位置采样轨迹，不输入导航。俯视截图是异步下一渲染帧，所存时间是请求时间，不能作精确同帧感知证据。右侧相机采用真实 debug 图像及其同帧检测，单独显示图像仿真时间和图龄；没有更改检测输入、灯光、物体位置、场景材质或动力学。绿色检测框表示已定位，不等于已确认身份或成功停靠。

## 本次实测

| 阶段 | 仿真起止时刻 | 段耗时 | 航程 | 终点表面水平距离 | 严格审核 |
| --- | --- | ---: | ---: | ---: | --- |
| 黄色管子 | 0.300–93.300 s | 93.0 s | 1.25 m | 1.233 m | 通过 |
| 黄色方块 | 94.600–132.933 s | 38.3 s | 1.93 m | 1.156 m | 通过 |
| 返回黄色管子 | 134.033–157.033 s | 23.0 s | 0.28 m | 1.193 m | 通过 |

总任务耗时 **156.733 仿真秒**（从第一段启动计算），累计航程 **3.484 m**，高层决策 API **11 次**，接触报告 **0 对**，没有冲量接触记录。[严格审核 JSON](audit.json) 与[阶段结果](evidence/semantic/stages/)保留运行时停靠及离线复核证据。物理日志绝对终止时刻约 157.233 s，与任务相对耗时不是同一字段。

本轮使用已归档、人工可审阅的有序 JSON，**没有重新调用中文任务解析**。单次结果不代表成功率。第三段仅移动约 0.28 m，返回同一语义物体允许停靠区，不能视为长距离往返或首次精确位姿复现。仍使用固定 Z=1 m、理想测距和真值位姿、正式 pipe/box 检测，不涉及浮漂识别。

## 留档与复现

完整原始录制保留在仓库 `logs/semantic_mission_demo_20261130/take01/sim/demo/`，含 786 组原始 RGB/俯视帧及 311 条 debug 记录；原始日志不纳入 Git。此目录保存视频、阶段图、[配置与运行证据](evidence/)、[证据哈希](evidence_sha256.json)、[录制与合成源码](source_snapshot/)和[回归测试](regression_tests.log)。

```bash
python3 scripts/run_semantic_trial.py \
  --policy qwen --env-file .env.semantic \
  --mission-config docs/validation/semantic_mission_20261129/qwen_yellow_pipe_box_pipe_v6/config/mission.json \
  --task-config config/semantic/stability_task.json \
  --model artifacts/detectors/hardening_20261116/best.onnx \
  --navigation-config config/navigation/profiles/stability_circular.json \
  --overrides config/experiments/hydro_components_fine_pool.json \
  --scene-file scenes/pool_platform_semantic.usda \
  --domain 218 --wall-limit 1000 --record-demo \
  --output logs/NEW_DEMO

python3 scripts/analyze_semantic_mission.py logs/NEW_DEMO --output logs/NEW_DEMO_AUDIT
python3 scripts/render_semantic_mission_demo.py logs/NEW_DEMO \
  --audit logs/NEW_DEMO_AUDIT/audit.json --output logs/NEW_DEMO_PRESENTATION
```

原单目标和未启用 `--record-demo` 的行为保持原入口。录制模块只订阅读取 debug 消息、保存图像和更改展示相机，不发布控制命令。额外渲染、JPEG 编码与 debug 发布会改变墙钟负载，不能假设每次云端闭环完全相同。首次回归命令未加载 ROS 环境而发生导入错误；加载 ROS 和项目依赖后 **153 项全部通过**，本目录测试日志为正确环境下的结果。
