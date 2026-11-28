# ROV 机载照明与图像处理（2026-11-18）

## 结论

当前画面暗不仅是颜色恢复的问题。在同一相机、同一目标、同一场景下改变灯光，目标原始 RGB 的亮度确实随补光增加。原语义场景已经包含一盏随体 SphereLight：`/World/ROV/InspectionLight`，强度 250、颜色 `(1,0.97,0.92)`；此前并非完全没有机载灯。

本轮新增可调双侧白色定向灯，在场景渲染阶段照亮物体，再由 OceanSim 相机执行原有水下衰减和散射。没有用后处理提亮替代灯光。灯作为 ROV 子节点随位姿运动，未修改池体、障碍物、目标布局或水动力参数。

光照不足会限制可恢复的信息，但不能据此把所有颜色误差归因于光照。原灰世界偏黄、深度边缘保护、材质与水体成像仍是独立问题。当前补光也没有让所有识别置信度提高。

## 实现与接口

- `scripts/rov_lighting.py`：配置校验和 USD 灯光创建。灯的局部 -Z 轴旋转至机体 +X 前向；真实 USD 测试验证 ROV 转向后灯随之转向。
- `config/lighting.json`：集中参数，默认 `mode=scene` 保留原场景效果。
- `config/lighting_profiles/inspection.json`：启用双灯，默认每盏归一化强度 450；替代原暖色全向灯。
- `config/lighting_profiles/off.json`：关闭受此接口管理的机载灯，环境光保留。
- `config/lighting_profiles/scene.json`：显式使用原场景灯。
- `run_semantic_trial.py --lighting-config`：冻结到运行目录的 `config/lighting.json`，子进程共享配置；`sim/lighting.json` 保存实际创建的 USD 路径。
- 直接启动仿真时可用 `ROV_LIGHTING_CONFIG` 指定 JSON 路径。直接在 Isaac 编辑器打开 USD 文件不会自动运行 Python 灯光插件，请使用下方启动脚本。

主要参数：

| 参数 | 当前候选值 | 含义 |
| --- | --- | --- |
| intensity | 450 | 每盏 USD 归一化渲染强度，不能当作瓦数或照度 |
| exposure | 0 | 灯光曝光倍率控制，不是相机自动曝光 |
| color_rgb | [1,1,1] | 中性白光，未启用色温覆盖 |
| positions_body_m | [[0.36,-0.24,0.16],[0.36,0.24,0.16]] | 相对 ROV 原点的米制安装位置 |
| radius_m | 0.025 | 发光球半径 |
| cone_half_angle_deg | 50 | 光锥半角，完整光锥约 100 度 |
| cone_softness | 0.4 | 光锥边缘柔化 |

可复制 inspection profile，添加 `intensity` 等字段覆盖默认值。暂不建议直接改成强光或自动调灯；模型训练光照分布尚未适配。

## 同视角实验

[三种目标总览](validation/rov_lighting_20261118/static_comparison/lighting_overview.png)：每行依次为原灯原图、双灯中档原图、双灯中档处理预览。另有每个目标的关灯/原灯/150/450/900 五档对照。

三种历史任务末次视角，固定机器人和相机世界位姿，环境灯、水体参数和曝光设置不变；每次换灯预热 45 帧。渲染记录中自动曝光直方图开关为 false。每个光照下的光学处理前参考与水下 RGB 来自同一个输入缓冲区；参考仍包含材质和场景灯光，不是空气真值。

目标掩码上的原始 RGB 加权亮度均值（编码值 0–255，非物理照度）：

| 目标 | 原机载灯 | 双灯 450/盏 | 同类别、IoU≥0.5 的 YOLO 分数变化 |
| --- | ---: | ---: | --- |
| 蓝管 | 6.39 | 12.13 | 0.950 → 0.940 |
| 黄箱 | 28.83 | 51.82 | 0.936 → 0.940 |
| 红箱 | 10.81 | 16.23 | 0.631 → 0.496 |

三者中档补光的目标颜色诊断均正确，目标像素中任意通道≥250的比例均为 0。颜色诊断使用离线目标框裁剪，不能替代真实运行链路的目标定位验证。关灯后目标颜色均变为 unknown，而部分形状框仍能检出。

**强光不是越亮越好。** 每盏 900 时红箱平均亮度提高到 27.12，但冻结 YOLO 在 0.45 门槛下漏检；不是高光截断造成，可能涉及训练分布和外观变化，尚未定位到模型内部原因。450 时红箱分数也降低，不能宣称补光提升了总体识别率。三帧历史视角不是独立检测基准。

## 导航回归

[蓝管轨迹](validation/rov_lighting_20261118/blue_navigation/trajectory.png)、[离线审核](validation/rov_lighting_20261118/blue_navigation/audit.json)：真实 Isaac + OceanSim + EGO + 部件水动力，规则策略，双灯 450，开启已知水质恢复预览，YOLO 与颜色定位仍使用原始成像经必要几何校正的输入。

- 初始未检出目标，执行 scan → approach → 完成验证。
- 25.6 s，129 帧，航程 0.811 m，无接触报告，离线审核通过。
- 最终水平表面距离约 1.139 m，任务设定 1 m，处于既有容差范围内。
- 一次蓝管回归不能代表所有场景稳定性；未重新运行 Qwen，未人工验收 GUI。
- 4 项配置/真实 USD 灯光测试、34 项视觉与导航配置回归通过。

## 运行

```bash
cd /home/ache/Coding/rov_navigation
python3 scripts/run_semantic_trial.py \
  --gui --policy rule \
  --task-config config/semantic/meeting/blue.json \
  --scene-file scenes/pool_platform_semantic_blue_search.usda \
  --vision-config config/semantic/vision_profiles/calibrated_restore.json \
  --lighting-config config/lighting_profiles/inspection.json \
  --domain 184 \
  --output "logs/lit_demo_$(date +%Y%m%d_%H%M%S)"
```

另开终端查看实际相机和处理预览：

```bash
cd /home/ache/Coding/rov_navigation
ROS_DOMAIN_ID=184 bash scripts/start_semantic_debug.sh
```

将 lighting profile 换成 scene.json 可比较旧效果；换成 off.json 可比较只有环境光的效果。用于实际导航的原图已经受到新增灯光影响，预览分流只能避免额外颜色后处理影响识别，不能隔离照明变化。

## 模型边界与留档

当前是 USD 定向灯照明结合 OceanSim 现有相机光学后处理，尚未显式模拟灯到目标的水中传播衰减，以及随照明方向、悬浮颗粒变化的体积后向散射。相机端仍有距离衰减/散射；不能称为完整主动水下光学模型。

本轮不重新使用历史颜色拟合 profile 跨照明条件外推。当前演示用与渲染器一致的已知参数 profile；真实相机需在实际灯、曝光、水体条件下验证和标定。补光解决光子输入问题，几何标定仍负责畸变与距离定位，二者不能相互替代。

原始数据在 `logs/rov_lighting_20261118/`；图、指标、导航审核和来源哈希在 [验证目录](validation/rov_lighting_20261118/README.md)。本轮未提交 GitHub，等待人工验收。
