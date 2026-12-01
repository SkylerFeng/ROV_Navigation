# 跨池连续巡检：三个不同目标与交错挡板

2026-11-30，按“不要短距离来回，创建更复杂场景”的要求新增独立 Highbay 场景。任务改为 **西侧黄色管子 → 中央黄色方块 → 东侧蓝色管子**，不重复目标。规则基线和真实 **qwen3.8-flash** 各完成一次，均为同一次连续仿真、三段停靠且逐段通过严格审核，零 PhysX 接触报告。

## 场景和难度

![场景布局与可通行区](geometry/layout.png)

起点 `[-5.0, 0.6, 1.0]`，三个目标中心分别为 `[-3.4,-1.1]`、`[0.3,0.9]`、`[4.1,-0.3]`，相邻中心距 **4.206 m、3.985 m**。即使用离线审核上限 1.5 m 的表面距离，加上物体外接圆，连续停靠区仍保守相隔 **0.587 m、0.366 m**，不能原地或微动完成切段。目标精确位置只用于建场景和离线检查；任务 JSON 只给颜色、类别、表面距离和粗略区域。

新增 4 个实际静态碰撞体：西侧南向挡板、东侧北向挡板、中央设备架、东侧设备岛。挡板让路线先从北侧通过西侧屏障，再从南侧通过东侧屏障；同色异类黄管/黄箱以及红箱干扰物保留。水体、池体扫描碰撞网格与旧场景一致，[USD 检查](usd_checks.json)核对了实际物体变换、碰撞 API、原池网格哈希和水体 prim。

[平面检查](geometry/layout_checks.json)加载真实池体静态碰撞先验和所有新增障碍，采用 0.05 m 栅格、0.4 m 圆形膨胀；起点安全，各目标都存在连通、可见的停靠格。这里假设未占据区域已知自由仅用于离线可行性检查，**不输入运行时地图，也不是 PhysX 碰撞证明**。运行时新增障碍仍靠相机距离观测建图，静态先验仍只有原池体。

## 两次实跑

| 运行 | 完成 | 任务仿真耗时 | 实测航程 | 高层 API | 接触报告 | 严格审核 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| [规则基线](rule_v1/audit.json) | 3/3 | 233.067 s | 10.272 m | 0 | 0 对 | 三段均通过 |
| [Flash Agent](qwen_v1/audit.json) | 3/3 | 168.533 s | 9.239 m | 6 | 0 对 | 三段均通过 |

同场景与参数各一次，允许任务内候选重选，不能据此估计稳定成功率或断言 Flash 比规则更高效。运行时成功和严格审核分别保存；本次没有正分离零冲量接近报告，也没有负分离或非零冲量接触记录。[机器汇总](summary.json)。

Flash 三段如下：

| 段 | 仿真绝对起止时刻 | 段耗时 | 航程 | 终点真值表面水平距离 | 严格审核 |
| --- | --- | ---: | ---: | ---: | --- |
| A 黄管 | 0.300–31.067 s | 30.767 s | 1.187 m | 1.084 m | 通过 |
| B 黄箱 | 32.100–91.633 s | 59.533 s | 3.583 m | 1.217 m | 通过 |
| C 蓝管 | 92.633–168.833 s | 76.200 s | 4.442 m | 1.143 m | 通过 |

![Flash 实测轨迹与分段时间](qwen_v1/mission_trajectory.png)

物理位置采样证实实际绕行：[挡板通过记录](barrier_crossings.json)中，Flash 在 **82.242 s、Y=+1.023 m** 通过西挡板的 X=-1.5 m 平面，在 **158.925 s、Y=-0.952 m** 通过东挡板的 X=1.8 m 平面，分别位于北侧、南侧开口。不是仅凭布局推断已经绕障。

段间状态连续保留：B 开始时 8,499 自由格、5,817 占据格和 2 个物体轨迹；C 开始时 15,229 自由格、6,595 占据格和 5 个物体轨迹。每段清除旧确认与目标覆盖，重新观察当前目标后才接近。[Flash 全事件](qwen_v1/semantic/events.jsonl)、[简明时间线](qwen_v1/agent_trace.md)、[阶段检测与结果](qwen_v1/semantic/stages/)。本轮直接加载审阅过的 JSON，6 次 API 全是运行中决策，没有另一次启动前语言解析。

## 仍需保留的问题

规则基线第三段存在一次明显停顿与转向：约 140–179 s，跟踪参考速度先指向西北，随后指向东南，ROV 在小范围内多次对准；179.367 s 记录 `navigation_no_progress`，随后重选接近候选并恢复前进，最终通过。第一、二段并未失败，也没有跳过第三段或修改完成判据。[规则时间线](rule_v1/agent_trace.md)、[规划记录](rule_v1/sim/plans.json)、[完整控制采样压缩包](rule_v1/sim/controls.json.gz)和全事件均保留。

已证实的是参考方向变化、对准与无进展恢复的时序，**还没有隔离证明是水流、样条形状、重新规划或跟踪相位哪一项单独导致**。Flash 本轮没有同类无进展事件；一次结果不能证明问题已经修复。本轮没有改导航控制算法来消除这段现象。

粗略区域提示是任务的一部分：西侧、中央、东侧三个人工矩形区域通过每段 `search_region` 显式指定，不能称为完全无先验搜索。起步第一段尚无目标检测，但初始扫描中黄箱也曾被提前观察；本场不是所有后续目标始终完全遮挡的迷宫。仍使用正式 pipe/box ONNX、固定 Z=1 m、理想距离与真值位姿、0.08 m/s 横流、部件水动力和原场景灯，不外推实机效果。

## 新 demo 与复现

- [2 倍速跨池 demo](mission_demo_2x_1080p.mp4)，约 1 分 35 秒。
- [完整 1 倍速 demo](mission_demo_1x_1080p.mp4)，约 2 分 59 秒。
- [预览图](preview.jpg)、[结果卡](result_card.png)、[视频参数](video_manifest.json)。

视频来自本次 Flash 连续实跑，不裁掉停顿或恢复。俯视仅后期提亮，目标标签和橙色障碍轮廓为离线展示；相机保留原检测输入亮度，检测框与图像同帧并显示图像时间。俯视采集是异步下一渲染帧，不能当作精确同帧感知证据。源采样约 5 Hz、俯视 1280×720、机载 640×360，合成 1080p/15 fps，通过重复帧编码，无生成式插帧。

```bash
python3 scripts/build_complex_semantic_scenes.py \
  --layouts config/semantic/mission_corridor_scenes.json \
  --suite-output logs/NEW_LAYOUT_PREVIEW_SUITE.json
# 上述 suite 仅为场景生成器产物；多段任务使用下方 mission 启动。
python3 scripts/check_mission_corridor.py --output logs/NEW_LAYOUT_CHECK

python3 scripts/run_semantic_trial.py \
  --policy qwen --env-file .env.semantic \
  --mission-config config/semantic/missions/cross_pool_inspection.json \
  --regions-config config/semantic/mission_corridor_regions.json \
  --task-config config/semantic/stability_task.json \
  --model artifacts/detectors/hardening_20261116/best.onnx \
  --navigation-config config/navigation/profiles/stability_circular.json \
  --overrides config/experiments/mission_cross_pool.json \
  --scene-file scenes/pool_platform_semantic_complex_mission_cross_pool.usda \
  --domain 221 --wall-limit 1500 --record-demo --output logs/NEW_CORRIDOR
python3 scripts/analyze_semantic_mission.py logs/NEW_CORRIDOR --output logs/NEW_CORRIDOR_AUDIT
python3 scripts/render_semantic_mission_demo.py logs/NEW_CORRIDOR \
  --audit logs/NEW_CORRIDOR_AUDIT/audit.json --output logs/NEW_CORRIDOR_VIDEO
```

[输入副本](inputs/)、[运行源码与 manifest 校验](source_verification.json)、各轮配置/事件/物理/阶段记录及最终工具源码均归档。全量传感器、诊断地图与原始录制在 `logs/semantic_mission_corridor_20261130/`。153 项语义回归通过，见[测试日志](regression_tests.log)；静态场景检查不替代上述真实闭环。工作仍在 `experiment/semantic-multistage-20261129` 实验分支，本轮未提交、推送或合并主线。
