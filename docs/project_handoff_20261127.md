# ROV 语义导航项目交接

状态核对日期为 **2026 年 11 月 27 日（北京时间）**。仓库位于 `/home/ache/Coding/rov_navigation`。当前主线是 **让 ROV 在 Highbay 水池中根据自然语言寻找初始不可见的目标，结合视觉观测、区域提示和行动反馈，绕障并停在目标表面附近**。

接手当前任务先读最新实验和限制，回顾项目发展则从第 1 节的历史时间线开始。早期原始数据的保留情况见 [历史结果索引](results_index.md)。

## 1. 当前状态与优先阅读顺序

| 顺序 | 文件 | 读完能回答的问题 |
| --- | --- | --- |
| 1 | [11 月 27 日三组新增复杂场景](validation/navigation_challenge_20261127/README.md) | 当前版本跑到了哪里，哪一场发生物理接触，哪些场景完成了停靠 |
| 2 | [11 月 27 日 Flash / Plus 对照](validation/qwen_model_comparison_20261127/README.md) | 为什么默认选 Flash，模型选择有哪些实测证据和限制 |
| 3 | [11 月 18 日稳定性修复](navigation_stability_20261118.md)及 [v13 三场结果](validation/navigation_stability_20261118/v13/README.md) | 可用于对照的历史基线，感知、搜索、引导和轨迹各改了什么 |
| 4 | [持续任务 Agent](underwater_vision_agent_20261116.md)及 [区域先验搜索](regional_agent_20261116.md) | Qwen、行动记忆、候选生成、区域切换和恢复如何配合 |
| 5 | [部件级水动力](component_hydrodynamics_20261102.md)及 [补光与视觉验证](lit_calibration_color_20261118.md) | 仿真物理和视觉实验验证到什么程度 |
| 6 | [项目 README](../README.md)及 [配置指南](../config/README.md) | 如何启动，哪些配置会覆盖默认值，去哪里调参 |

本地 `main` 在核对时的 HEAD 是 `489bd68`，对应 11 月 18 日导航稳定性归档。工作区另有视觉标定与补光、Qwen 默认模型、新场景配置和 11 月 27 日实验资料等未提交改动。接手时先看 `git status --short` 和 `git log -5 --oneline`，以当前工作区与实验快照为准。按用户此前的工作约定，保留现有改动和历史证据，Git 提交和推送以用户明确指令为准。`logs/` 受 Git 忽略规则管理，换机器时需要单独迁移原始日志及本机运行依赖。[版本管理记录](version_control.md) · [Git 忽略规则](../.gitignore)

### 历史时间线

| 阶段 | 原来的问题、改动与验证 | 证据 |
| --- | --- | --- |
| 10 月 14–15 日，固定目标导航 | 在早期水池中用相机深度建图、A* 引导与 EGO 局部规划到达预设终点。Slalom 曾中途反复转向，随后修正低速朝向、引导拐角、重规划调度和终端接近。最终 baseline、slalom、gates、pillars、mixed 各完成一次。 | [五场回归与转向修复](slalom_turn_fix_20261015.md) |
| 10 月 27–28 日，水动力和 Highbay | 从固定阻尼和近中性浮力近似推进到浮力、相对水流阻力和推进器一阶滞后。随后在 `Platform_black_water.usda` 的水下场景复验点云建图与 A*/EGO。Mixed 的旧布局把绕行挤到池边，局部规划反复拒绝轨迹。调整布局后，Slalom、Gates、Mixed 各完成一次。 | [初版水动力](hydrodynamics_20261027.md) · [Highbay 三场复验](platform_three_hydro_navigation_20261028_verified.md) |
| 11 月 2–4 日，姿态耦合与部件水动力 | 旧集中力模型在对称水平初态缺乏激发俯仰、横滚的力矩。先引入作用点偏移等机制并做急停对照，再根据 ROV 网格分布计算阻力和力矩。完成急停、滑行、转向响应探针及 Mixed 导航。姿态幅值和水动力系数仍需实机辨识。 | [姿态耦合](hydrodynamics_coupled_20261102.md) · [部件级水动力](component_hydrodynamics_20261102.md) |
| 11 月 4–11 日，从规则到真实 Qwen | 先完成 YOLO 与测距定位、规则搜索与接近，再接入 Qwen/DeepSeek JSON 适配。11 月 5 日归档的云端接口采用本地模拟测试，后续才有真实 `qwen-plus` 闭环。为处理过早报告失败和动作缺字段，加入允许动作、ID 校验、刷新后复核与重试。11 月 11 日蓝管和黄箱通过严格审核，红箱停靠但有遮挡板接触。 | [语义导航归档](semantic_release_20261105.md) · [Qwen 失败诊断](qwen_navigation_fix_20261110.md) · [组会三条指令实测](meeting_report_20261111.md) |
| 11 月 16–18 日，任务反馈和复杂场景稳定性 | 在原有状态机与目标记忆上补充跨轮行动结果与失败视点限制，加入人工粗略区域。初版正确区域提示未显示效率收益，换区随后改用覆盖、独立扫描与剩余可达视点判据。难例训练提升了离线检测指标，但该阶段的三场闭环仍超时。再修复细管过滤、重复硬边距和中间段交接后，v13 三场各一次通过严格审核。视觉标定、补光和颜色处理是同期独立实验。 | [Agent 改动](underwater_vision_agent_20261116.md) · [区域对照](regional_agent_20261116.md) · [难例与超时](complex_hardening_20261116.md) · [v13 稳定性修复](navigation_stability_20261118.md) · [视觉验证](lit_calibration_color_20261118.md) |
| 11 月 27 日，模型选型和新场景 | 同输入回放后选 Flash 作为当前默认模型。随后用三个新布局做压力测试，前两场停靠且只有池壁接近报告，第三场与 `EastIslandB` 有冲量接触并在换区前终止。旧 v13 基线、模型对照、新场景属于三个实验批次。 | [模型对照](validation/qwen_model_comparison_20261127/README.md) · [新场景结果](validation/navigation_challenge_20261127/README.md) |

## 2. 系统分工

```mermaid
flowchart TD
    A[自然语言指令与可选区域提示] --> B[解析目标类别、颜色和停靠距离]
    C[OceanSim 相机图像、距离与仿真位姿] --> D[YOLO、颜色判断、目标定位与地图更新]
    B --> E[Agent 状态、行动历史、区域与候选]
    D --> E
    E --> F[Qwen 选择受约束的 JSON 动作]
    F --> G[用最新观测校验动作]
    G --> H[A* 引导、EGO 样条、跟踪控制与水动力]
    H --> I[观察目标、到达、受阻、超时或停靠验证]
    I --> E
    H --> C
```

| 模块 | 实现和入口 |
| --- | --- |
| 水池与传感器 | Isaac Sim 5.1 加载 OceanSim Highbay 的 `Platform_black_water.usda`，使用其中的水体资产和场景碰撞。相机使用 OceanSim `UW_Camera`。水体外观由渲染提供，ROV 受力由项目的水动力代码施加。[Platform 导航说明](platform_ego_navigation_20261028.md) · [仿真入口](../scripts/run_sim.py) |
| 水动力与跟踪 | ROV 作为一个刚体，把网格上 1,127 个几何连通片聚合为 8,441 个表面采样，用面积、法线和相对水流求合力及合力矩，另处理浮力、附加质量、水流和推进响应滞后。连通片是几何分组。轨迹跟踪使用速度前馈和位置比例反馈，底层平移速度用 PI。水动力系数为工程近似。[部件级水动力](component_hydrodynamics_20261102.md) · [跟踪代码](../scripts/tracking_control.py) |
| 检测、颜色与定位 | YOLO11n 检测管子和方块，部署为 ONNX。原始水下图像上的 RGB 直方图模型判断黄、蓝、红及背景。利用颜色前景、有效距离、相机内参和位姿反投影得到可见表面位置，经多帧匹配和冲突检查后形成可接近目标。正式复杂场景显式用 `artifacts/detectors/hardening_20261116/best.onnx`。[感知代码](../scripts/semantic_core.py) · [难例训练和验证](complex_hardening_20261116.md) |
| 位姿与地图 | `/rov/odom` 由 Isaac 直接发布刚体世界坐标中的位置、姿态和线速度。定位使用仿真相机位姿和理想距离。实际传感器里程计及 IMU、DVL、视觉融合属于后续工作。语义层通过观测占据栅格、Dijkstra 可达性和射线可见性生成候选，复杂套件额外加载已知静态池体碰撞先验。[里程计发布](../scripts/run_sim.py#L330) · [可达性](../scripts/semantic_reachability.py) · [静态池体先验](../scripts/static_collision_prior.py) |
| LLM 与 Agent | `qwen3.8-flash` 是当前工作区默认模型。启动前解析单目标指令，运行中读取结构化文字和候选 ID，返回 `scan`、`explore`、`approach`、`hold` 或 `report`。Agent 管理状态、任务内记忆与反馈，本地执行器检查动作有效性、规划与停靠。支持固定世界 `Z=1.0 m` 的单目标寻找和接近，区域由 `--search-region` 或配置显式指定。[模型配置](../config/semantic/providers.json) · [指令解析](../scripts/semantic_instruction.py) · [决策接口](../scripts/semantic_llm.py) |
| 导航与完成验证 | A* 在已膨胀占据地图上生成引导，EGO Planner 生成三次 B 样条并重新规划。目标确认后才生成接近候选，最后检查目标身份、新鲜度、表面距离、朝向、低速保持。探索和接近时持续更新观测。[导航状态机](../scripts/semantic_navigation.py) · [A* 引导](../ros_ws/src/plan_manage/include/ego_planner/observed_guide.h) · [EGO 轨迹交接](../ros_ws/src/plan_manage/src/ego_replan_fsm.cpp#L634) |

行动结果包含候选、开始及结束时间、状态与原因。默认最近 12 次行动进入后续 Qwen 请求，探索候选还受失败位置排除、冷却和重复尝试限制。每次独立任务重新建立记忆，`agent_memory.json` 留给离线回溯。用户此前比较过 AquaCap 的执行历史与失败记忆，那篇文章的自动诊断与改控制程序属于参考方向，当前项目的纠错是任务内动作重选和有限恢复。[Agent 实现](../scripts/semantic_agent.py) · [有超时反馈的实际时间线](validation/navigation_stability_20261117/v9/west_baffles/agent_trace.md)

## 3. 实验与已知问题

### 11 月 27 日新增复杂场景

三场分别测试交错挡板绕障、L 形挡板遮挡和错误区域提示。每场真实调用 Flash，Isaac 无窗口运行并渲染相机。正式配置使用 0.08 m/s 横流、0.4 m 障碍膨胀和固定高度。目标起步均未检出。物体真值来自实验场景标签，用于离线画图与审核。

| 场景 | 仿真时间 | 航程 | 运行结果 | 物理记录及严格审核 |
| --- | ---: | ---: | --- | --- |
| `sluice_slalom`，交错挡板找蓝管 | 207.6 s | 7.90 m | 完成停靠，距目标表面 1.031 m | 池壁最小分离 0.0845 m，冲量 0，审核未通过 |
| `occluded_service_bay`，遮挡检修区找红箱 | 205.3 s | 6.16 m | 三次候选受阻后完成停靠，距目标表面 0.949 m | 池壁最小分离 0.1423 m，冲量 0，审核未通过 |
| `wrong_hint_split_rack`，错误区域提示找黄箱 | 117.5 s | 4.53 m | 东侧对准无进展，未到达换区阶段 | 与 `EastIslandB` 有冲量接触，峰值约 0.0701 N·s，审核未通过 |

第三场约 97.9 仿真秒开始记录设备接触，约 102.1 秒记录 `blocked_goal`。随后进入另一个探索动作的入口对准，最终以 `alignment_without_progress_no_certified_escape` 停止。近期若要继续修复，优先对齐这段的地图快照、候选坐标、规划器状态、ROV 姿态和碰撞记录，核对 `semantic_alignment.py`、`semantic_escape.py`、`semantic_navigation.py` 与 `local_map.py`。现有证据可定位接触和终止顺序，地图、跟踪和对准各自的贡献还需要复现核实。[三场实测轨迹](validation/navigation_challenge_20261127/complex_scenes.png) · [黄箱失败时间线](validation/navigation_challenge_20261127/wrong_hint_split_rack/agent_trace.md) · [黄箱物理及运行记录](validation/navigation_challenge_20261127/wrong_hint_split_rack/sim/run.json)

**审核口径。** `runtime_status=SUCCEEDED` 表示运行时通过任务停靠条件。`offline_verified` 还要求时钟有效、终点距离与目标定位误差达标，以及 `contact_pairs == 0`。PhysX 的报告可包含正分离距离、零冲量的接近情况。`contact_evidence` 将接近与负分离或非零冲量的证据区分开。`contact_pairs` 计碰撞体对，同一对可持续报告多次。前两场停靠和定位满足判定，只因零报告条件未通过。保持原口径复查历史对照，分析时分别列出停靠、接近报告和实际接触。[审核实现](../scripts/analyze_semantic_trial.py#L74) · [新增场景汇总](validation/navigation_challenge_20261127/README.md)

### 11 月 27 日模型对照与默认选择

Plus 是首次归档和历史 v13 实跑使用的模型。11 月 27 日比较了 `qwen-plus` 和 `qwen3.8-flash`，相同观察输入的 40 对主回放中，两者都通过 40 次校验并选择相同动作、候选点和对象。决策 API 墙钟中位耗时为 Plus 1.59 s、Flash 1.30 s。闭环各跑三场，Flash 停靠 3/3、严格审核 2/3，Plus 分别为 1/3、1/3。实跑会随运动、地图及观测演化，这些样本只能支持当前配置的选型，无法单独归因于模型或外推稳定成功率。

常用指令两者各 20/20，边界指令 Plus 24/24、Flash 22/24。专项英文 `Stay at the current depth ...` 用例 Plus 3/3、Flash 0/3，中文对应措辞两款均 3/3。随后按用户要求把本地 `providers.json` 默认项改成 `qwen3.8-flash`，保留 `qwen-plus` 供显式覆盖和复现历史对照。模型对照场景属于历史复杂场景，与本日新增三场是两个批次。[模型对照报告](validation/qwen_model_comparison_20261127/README.md) · [响应耗时图](validation/qwen_model_comparison_20261127/api_latency.png) · [配对轨迹](validation/qwen_model_comparison_20261127/paired_trajectories.png)

### 11 月 18 日稳定性基线

保留旧场景布局的 v13 正式实跑使用 Plus。西侧挡板 `west_baffles` 103.6 s、4.05 m，东侧设备 `east_equipment` 171.7 s、7.21 m，错误提示 `wrong_hint_box` 307.8 s、12.97 m。三个任务各一次，均零报告且通过严格审核。和 v9 对照时，西侧任务从 390.6 s 未完成、12.68 m，变为这轮的成功记录。v13 与新场景不可直接比较成功率。

修复内容包括低占比细管的多帧确认、区域换区前检查剩余有收益的可达视点、去掉已膨胀地图上的重复 0.1 m 硬偏移、在合适的中间点用实测位置和速度衔接下一段。主动扫描、入口对准和跟踪纠偏都可能转向，定位轨迹异常时结合动作阶段与速度、航向曲线。[修复记录](navigation_stability_20261118.md) · [前后轨迹](validation/navigation_stability_20261118/before_after_paths.png)

### 视觉与组会材料

水下视觉参考了 Shortis 的水下相机标定、Ancuti 等的颜色平衡与融合，以及 Sea-Thru 的成像思路。现有实现包括 OpenCV 棋盘格标定和验证、灰度增强、受限的距离相关衰减和散射补偿，以及机载双灯。仿真相机为零畸变针孔模型，真机舱窗折射标定待后续验证。补光使原始图像中的完整棋盘格检出从 3/24 增至 13/24，灰度 CLAHE 对应 18/24 与 21/24。补偿后部分目标更接近同帧渲染参考，但这批冻结 YOLO 对照未看到稳定下游收益，红箱恢复后未匹配。正式导航使用原始水下图像，视觉处理可作为预览或离线验证。[标定和颜色报告](lit_calibration_color_20261118.md) · [棋盘格图](validation/lit_calibration_color_20261118/geometry/checkerboard_overview.png) · [颜色对照图](validation/lit_calibration_color_20261118/color/medium_overview.png)

此前组会重点依次是部件级水动力、语言指令与 YOLO 导航接入、任务反馈和区域先验、复杂场景稳定性。组会表述可以从输出轨迹的折返或停顿切入，随后说明日志证据、具体修复和效果图。[11 月 11 日组会材料](meeting_report_20261111.md) · [11 月 19 日提纲](meeting_outline_20261119.md)

## 4. 运行、复现和取证

本机依赖为 `/home/ache/isaac-sim`、`/home/ache/OceanSim-Highbay`、`/opt/ros/humble`、已构建的 `ros_ws/install` 及 `.venv/semantic_ros`。本机凭据通过 `.env.semantic` 读取，Qwen 的密钥变量为 `DASHSCOPE_API_KEY`。只检查密钥是否就绪，交接材料和实验报告应排除凭据内容。`ROV_LLM_MODEL`、`ROV_LLM_BASE_URL` 优先于 provider 配置，复现实验时核对每次运行的 `config/providers.json` 与 `instruction.json`。

从项目根目录用当前配置串行跑三场，删去 `--gui` 即为无窗口运行。

```bash
cd /home/ache/Coding/rov_navigation
python3 scripts/run_semantic_diversity.py \
  --cases config/semantic/challenge_suite.json \
  --gui --domain 190 \
  --output "logs/challenge_gui_$(date +%Y%m%d_%H%M%S)"
```

另一个终端打开同一 ROS domain 的调试窗口，可以观看地图、决策、相机和 YOLO 检测叠加。

```bash
cd /home/ache/Coding/rov_navigation
ROS_DOMAIN_ID=190 bash scripts/start_semantic_debug.sh
```

单场测试可直接调用 `scripts/run_semantic_trial.py`，以挑战套件对应项为参数来源。加 `--check-config` 可以先检查有效配置。`--model` 指 YOLO 权重，LLM 模型从 provider 配置或环境变量选择。[挑战套件](../config/semantic/challenge_suite.json)

可以从仓库根目录重新审核已有运行并绘图。下面只读取原始仿真数据，将导出文件放到新的日志目录。

```bash
python3 scripts/package_complex_semantic.py logs/challenge_20261127_v1 \
  --cases config/semantic/challenge_suite.json \
  --layouts config/semantic/challenge_scenes.json \
  --output "logs/challenge_review_$(date +%Y%m%d_%H%M%S)"
```

| 证据 | 用途 |
| --- | --- |
| `logs/challenge_20261127_v1/<case>/` | 最新复杂场景完整原始运行。保留相机、地图、规划器、控制和碰撞记录 |
| `logs/qwen_model_comparison_20261127/` | Flash / Plus 回放、配对 Isaac 运行及本地复现脚本 |
| `logs/stability_20261118/v13/<case>/` | 11 月 18 日三场正式基线原始数据 |
| `instruction.json`、`config/`、`manifest.json` | 核对解析结果、有效配置、输入和二进制来源 |
| `semantic/events.jsonl`、`agent_trace.md`、`semantic/diagnostics/` | 对齐检测过滤、候选、API 响应、后续校验、动作结果及相应快照。诊断快照保留在原始运行目录，归档报告以精简证据为主 |
| `sim/run.json`、`sim/controls.json`、`navigation.log` | 核对物理报告、实际速度与姿态、规划失败和跟踪过程。仿真秒与 API/启动墙钟秒分别比较 |
| `audit.json`、`trajectory.png`、`latest_detection.jpg` | 查看统一口径的审计、实际轨迹和末次检测快照 |

配置集中在 `config/semantic/{providers,task,runtime,agent,vision,search_regions}.json` 及 `config/navigation/`。新增布局从 [challenge_scenes.json](../config/semantic/challenge_scenes.json) 生成 USD 和套件。诊断建议先复用已有日志和稳定基线；首次复现保持相同场景、模型、水动力、碰撞判定和任务超时。按用户新任务安排下一步，候选方向是先处理有冲量的设备接触，再对齐蓝管与红箱的近壁阶段，最后做同场景重复对照。区域先验消融、任务内记忆消融、传感器里程计及跨任务记忆仍可作为后续议题。

## 5. 粘贴到新对话的 Prompt

```text
请接手我的 ROV 语义导航项目，工作目录是 /home/ache/Coding/rov_navigation。

请先读取 docs/project_handoff_20261127.md，按其中的顺序核对最新实验报告、历史基线、配置和相关日志。先检查 git status --short 与 git log -5 --oneline，保留工作区已有改动。主要依据当前源码、每次运行的配置快照和原始记录陈述事实。

请按第 1 节的历史时间线，用 5–6 个阶段回顾从早期固定目标导航到当前语义导航的演变。每个阶段用一两句话说明当时的问题、做过的修改和验证结果，附上对应文档。然后简要说明项目目前做到哪、还有哪些问题。如果我在末尾附了接续任务，再按该任务开展工作。

请特别注意两批 11 月 27 日实验的区别。Flash / Plus 对照与新增三个 Highbay 场景是不同批次。当前默认模型是 qwen3.8-flash，历史 v13 用 qwen-plus。区分运行时停靠成功、零 PhysX 报告审核、正分离零冲量的接近报告，以及有冲量的实际接触。本地 /rov/odom 数据来自仿真真值，Agent 的失败记忆作用于同一次任务的后续动作。涉及异常时，先对齐仿真时间上的相机与检测、候选与决策、规划与跟踪、物理接触，再判断原因。沿用已有场景和日志做可复查的对照。密钥只通过本机环境读取。Git 提交和推送按我明确授权执行。

```

如果要直接接续最近的问题，可以在提示词末尾加上这段。

```text
请基于已有记录分析 wrong_hint_split_rack 在 EastIslandB 附近的受阻、接触和对准停滞，定位最先出现异常的环节，区分已证实的现象和待验证的原因。请先给我证据和最小复现实验方案。
```
