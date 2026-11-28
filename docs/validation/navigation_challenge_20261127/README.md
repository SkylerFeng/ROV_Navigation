# Highbay 复杂场景导航测试

2026 年 11 月 27 日新增三个独立场景，在同一 Highbay 水池中测试交错绕障、遮挡后识别和错误区域提示。每场用真实 `qwen3.8-flash` 调用运行一次，Isaac Sim 以无窗口模式渲染相机。三个场景均沿用部件级水动力、0.08 m/s 横向水流、0.4 m 障碍膨胀和 A*/EGO 导航。起步时均未检出目标，目标精确位置用于离线审核和图示。

| 场景 | 测试内容 | 运行结果 | 仿真时间 | 实测航程 | 最终目标表面水平距离 | 严格审核 |
| --- | --- | --- | ---: | ---: | ---: | --- |
| [交错挡板找蓝管](sluice_slalom/trajectory.png) | 通过错开的挡板和设备，观察被挡住的蓝管 | 完成停靠 | 207.6 s | 7.90 m | 1.031 m | 未通过，池壁接近报告 |
| [遮挡检修区找红箱](occluded_service_bay/trajectory.png) | 从侧面观察 L 形挡板后的红箱，受阻后更换候选 | 完成停靠 | 205.3 s | 6.16 m | 0.949 m | 未通过，池壁接近报告 |
| [错误提示找黄箱](wrong_hint_split_rack/trajectory.png) | 先搜东侧设备区，再检验能否切换到黄箱所在的西侧 | 对准停滞后终止 | 117.5 s | 4.53 m | 6.747 m | 未通过，与东侧设备接触 |

蓝管与红箱场景各有一对池壁 PhysX 报告，最小分离距离分别为 0.0845 m、0.1423 m，最大冲量均为零。严格审核要求零接触报告。红箱场景记录了两次探索候选受阻和一次接近候选受阻，随后在新的停靠候选完成验证。错误提示场景先发生一次 `blocked_goal`，随后在东侧设备 `EastIslandB` 附近对准停滞。设备接触的最大冲量模长约为 0.0701 N·s，系统没有找到符合检查条件的脱离路径并终止任务，未切换到西侧。一次运行用于定位问题，重复稳定性留待进一步测试。

[三场实测轨迹总图](complex_scenes.png) · [PDF](complex_scenes.pdf) · [指标 JSON](summary.json)。各场目录还保存最后一帧相机图、检测叠加图、Agent 时间线、物理接触汇总和完整审核。原始同步传感器与地图快照在 `logs/challenge_20261127_v1/`。

静态检查核对了池体碰撞网格哈希、水体 prim、新增障碍碰撞及停靠位置的平面可达性。分别有 522、168、288 个约 1 m 的停靠栅格同时满足平面连通性和采样视线检查。该检查使用已知几何和固定高度投影，实测结果以物理日志及审核为准。[USD 检查](usd_checks.json) · [布局检查](layout_checks.json) · [输入校验值](input_hashes.json)

从仓库根目录串行运行三场，添加 `--gui` 可在 Isaac Sim 中观看。

```bash
python3 scripts/run_semantic_diversity.py \
  --cases config/semantic/challenge_suite.json \
  --domain 190 \
  --output "logs/challenge_$(date +%Y%m%d_%H%M%S)"
```

布局由 [challenge_scenes.json](../../../config/semantic/challenge_scenes.json) 定义，生成后通过 [challenge_suite.json](../../../config/semantic/challenge_suite.json) 指定每场的指令、区域先验和导航配置。

```bash
python3 scripts/build_complex_semantic_scenes.py \
  --layouts config/semantic/challenge_scenes.json \
  --suite-output config/semantic/challenge_suite.json
```
