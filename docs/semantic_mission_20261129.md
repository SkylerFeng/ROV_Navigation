# 连续多目标语义导航：设计与使用（2026-11-29）

本轮将单目标搜索/接近扩展为**同一次 Isaac 仿真中的有序任务**。例如：先找到黄色管子并在其表面一米处停稳，再找到红色方块并停稳；也支持重复目标 A→B→A。目标由颜色、类别和表面停靠距离定义，不从任务配置接收物体世界坐标。

## 采用的方法

采用“确定性任务序列器＋既有单目标语义执行器”。上层保存有序步骤、当前索引、超时、成功证据和失败结果；每段继续使用原检测、目标确认、Qwen/规则选择、A*/EGO 和停靠验证。Qwen 不能自行跳段或宣告整条任务成功。

调研依据为 [Nav2 Waypoint Follower](https://github.com/ros-navigation/navigation2/tree/main/nav2_waypoint_follower) 的顺序编排/当前索引/失败停止模式，以及 [GOAT-Bench](https://arxiv.org/abs/2404.06609) 提出的连续语义目标与记忆问题。实际阅读范围是官方 README、FollowWaypoints action 定义和 GOAT 摘要，[来源记录](references/semantic_mission_20261129/sources.json)保留日期及哈希。本项目没有改用 Nav2、没有预先给定整条坐标路径，也不声称复现 GOAT 的开放词汇与多模态基准。

### 每段状态

```mermaid
flowchart LR
    A[当前语义目标] --> B[扫描 / 地标重观察 / 搜索]
    B --> C[新视觉确认与安全接近]
    C --> D[身份 + 距离 + 朝向 + 低速保持]
    D --> E{当前段通过?}
    E -->|是且有后续| F[保持并切换目标]
    F --> A
    E -->|最后一段通过| G[整条任务成功]
    B --> H[本段失败或超时]
    C --> H
    H --> I[整条任务失败，保留已完成段]
```

- 在同一仿真、同一物理状态和同一 ROS 图中连续执行；不重启、传送 ROV 或重置位置。
- 每段独立的 task_id、当前目标、搜索 Agent、观察覆盖、失败尝试、视觉确认与 API 调用预算。旧段 API 响应/动作 ID 不能直接进入新段。
- 保留几何占据图、自由空间及物体 ID/观测位置；切换目标时清除旧确认计数，要求新段内重新取得足够连续视觉证据。只凭历史目标位置不能判停靠成功。
- 清除目标相关的 inspected、scan_positions、visits，避免把“为 A 看过”直接当作“为 B 搜索过”。这是保守实现，可能增加扫描，不等于跨任务最优记忆。
- 有稳定类别锁定且 300 s 内观察过的匹配地标，可以指导朝向和生成 EXPLORE 重观察候选；候选只在已观测自由空间可达、视线通过已知自由单元时产生，始终不升级成陈旧 APPROACH。受现有失败点/尝试预算约束。
- 段间最多补足一轮 360° 扇区观察；发现当前目标后提前交回原确认/接近流程，超时仍有界。它沿用已有扫描/转向控制，没有新增水下转向安全证明。
- 第一段成功只写阶段结果，最终 result.json 和 SUCCEEDED 只在全段完成时发布；不让仿真在 A 后提前退出。
- 中间段失败立即停止，不跳过后继续把后段算成功。当前仅支持 failure_policy=stop，不支持自动跳过、崩溃后恢复或任意在线改任务。

## 实现入口

| 文件 | 职责 |
| --- | --- |
| scripts/semantic_mission.py | 队列配置校验、顺序进度、地标重观察候选；ROS 无关 |
| scripts/semantic_mission_navigation.py | 分段落盘、保持切换、几何/地标保留与确认重置 |
| scripts/semantic_mission_instruction.py | 独立的有序自然语言解析及本地校验；原单目标解析契约不变 |
| scripts/semantic_navigation.py | 调用任务序列器，保留原单段执行与完成判定 |
| scripts/run_semantic_trial.py | 一次启动全部进程，冻结 mission/regions 和有效配置 |
| scripts/analyze_semantic_mission.py | 逐段离线真值审核、独立仿真位置核对、接触口径和轨迹图 |
| scripts/semantic_debug.py / semantic_debug_viewer.py | 当前段、已完成数、总段数与状态显示 |

## 使用方法

保留正式双类检测、原始图像、部件水动力、固定世界 Z=1 m 和 0.4 m 膨胀。以下不是浮漂导航。任务步骤限制 2–8 个，pipe/box、yellow/blue/red；距离范围 0.6–1.5 m。相同颜色且相同类别的多个实例暂不区分，“A/B”本身若没有物理描述不能解析。

### JSON 有序任务

示例见 [黄管→红箱](../config/semantic/missions/yellow_pipe_red_box.json)和 [黄管→黄箱→返回黄管](../config/semantic/missions/yellow_pipe_box_pipe.json)。每段可选 search_region（显式地区名称），没有该字段则不继承前段区域偏好。

```bash
python3 scripts/run_semantic_trial.py \
  --policy rule \
  --mission-config config/semantic/missions/yellow_pipe_red_box.json \
  --task-config config/semantic/stability_task.json \
  --model artifacts/detectors/hardening_20261116/best.onnx \
  --navigation-config config/navigation/profiles/stability_circular.json \
  --overrides config/experiments/hydro_components_fine_pool.json \
  --scene-file scenes/pool_platform_semantic.usda \
  --domain 216 --wall-limit 850 --output logs/NEW_MISSION
```

改为 --policy qwen --env-file .env.semantic 可在同一任务编排下调用 Qwen 选择单段动作。添加 --check-config 可先校验不启动仿真；添加 --gui 观看场景。

### 中文顺序指令

```bash
python3 scripts/run_semantic_trial.py \
  --policy qwen --env-file .env.semantic \
  --mission-instruction '先找到黄色管子并在它表面一米处停稳，再找到黄色方块并在它表面一米处停稳，最后返回黄色管子并在它表面一米处停稳。' \
  --task-config config/semantic/stability_task.json \
  --model artifacts/detectors/hardening_20261116/best.onnx \
  --navigation-config config/navigation/profiles/stability_circular.json \
  --overrides config/experiments/hydro_components_fine_pool.json \
  --scene-file scenes/pool_platform_semantic.usda \
  --domain 216 --wall-limit 1000 --output logs/NEW_TEXT_MISSION
```

三种输入 --instruction / --mission-config / --mission-instruction 互斥。原 --instruction 仍按单目标契约处理，连续目标必须显式使用新接口，避免静默改变历史命令含义。

未明确顺序、缺颜色/类别或 A/B 未定义应澄清；下潜、移动目标、抓取及最近/最大关系仍不支持。启动前解析拒绝不启动仿真。自然语言解析依赖模型，格式/范围校验不能保证所有语义错误都被检测；正式复现实验优先使用审阅后的 JSON。

--task-config 为所有段的基础参数，每段只覆盖目标、距离、指令、时限。每段有 timeout_sim_s，整条也有总时限；文本解析默认总限为各段上限相加及段间保持。API 调用上限按段计算，累计调用和耗时同时保留。

### 审核与观察

```bash
python3 scripts/analyze_semantic_mission.py logs/NEW_MISSION \
  --output logs/NEW_MISSION_AUDIT
ROS_DOMAIN_ID=216 bash scripts/start_semantic_debug.sh
```

原单目标 analyze_semantic_trial.py 遇到多段任务会明确要求使用多段审核，避免只审最后一段就宣告成功。

每次输出：config/mission.json、config/regions.json、effective_config.json、manifest.json；semantic/stages/每段的 result、目标确认快照、Agent 与地图；mission_progress.json 中间进度；最终 semantic/mission_result.json 与 result.json。原始 events.jsonl 为所有段共用一条仿真时间线。

审核逐段核对目标、顺序、开始/结束时刻、段内新鲜观测、速度/朝向/距离/保持证据，比较独立 sim/run.json 位置采样及离线目标几何；全任务仍保留零接触报告的严格口径。正分离零冲量单列为接近报告，不说成有冲量碰撞。多段接触分配使用 pair 的聚合起止时间保守重叠，不等同逐接触事件精确分段。

## 本轮验证资料

逐轮实跑、失败原因、修复范围、轨迹和局限统一归档于 [连续多段验证](validation/semantic_mission_20261129/README.md)。规则策略的 A→B 成功不代替 Qwen 对照，不把某一序列成功外推为所有目标组合成功；已知失败必须并列报告。

当前仍是仿真真值位姿与理想距离，单一 Highbay、固定高度、静态物体。没有同时实现 SLAM、动态障碍或任意三维巡检。没有提交或推送 Git，保留用户工作区此前的检测实验与规划文档。
