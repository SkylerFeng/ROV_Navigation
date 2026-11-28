# 水下相机标定与颜色恢复优化（2026-11-18）

本轮在导航稳定性版本上优化视觉前端。三篇论文 PDF 已重新阅读，SHA256 与 [原来源记录](references/underwater_vision_sources_20261116.json)一致。改动、图像和验证结果保留本地等待验收；本轮没有提交 GitHub。

## 方法与论文的对应关系

| 论文 | 本轮采用的思路 | 实现边界 |
| --- | --- | --- |
| Shortis (2015), Calibration Techniques for Accurate Measurements by Underwater Camera Systems | 标定需覆盖工作视场和距离，重投影误差之外还需独立长度验证 | 强化中心投影经验标定及独立长度检查；尚未实现显式平面舱窗折射模型 |
| Ancuti et al., Color Balance and Fusion for Underwater Image Enhancement | 结合曝光与细节的多尺度融合 | 新增只融合标量亮度的 luma_fusion，再对同像素 RGB 同比例缩放；避免全图灰世界造成补黄。不是论文逐像素复现 |
| Akkaynak & Treibitz (2019), Sea-thru | 区分直接衰减、后向散射并利用距离约束 | 成对参考参数拟合、有界逆恢复及深度边缘保护；未实现完整 Sea-thru 的单幅暗像素、局部照明和距离相关衰减估计 |

[本轮论文复核记录](references/underwater_vision_review_20261118.json)。PDF 仅放在临时目录，不复制进仓库。

## 1. 几何标定与定位

实现入口为 scripts/calibrate_underwater_camera.py、scripts/validate_underwater_geometry.py 和 VisionFrontend。

- 默认保留 plumb_bob，支持显式选择 rational_polynomial；不自动根据测试数据换模型。
- 每五个有效视图留出一个，不参与内参拟合。留出视图用一半角点估计位姿，另一半角点评估预测误差。
- 仅根据训练误差诊断异常视图，报告剔除清单；拒绝靠丢弃大量视图降低 RMS。
- 报告逐视图 RMS、内参标准差、4×3 空间误差、8×6 覆盖度、距离和倾角范围。这些是诊断，不是完整折射不确定度。
- 新增长度验证：输入两端原始像素、两端距离和独立测得长度，反算三维长度检查。不能用同一次 PnP 的反算距离冒充独立测量。
- input_depth_type 明确区分 ray_range 与 optical_z。光轴 Z 先根据原始畸变像素射线换为射线距离，然后与 RGB 使用同一映射校正。RGB 用线性插值、距离用最近邻；越界距离置无效。
- 显式标定分辨率必须与图像一致；不支持的畸变模型即使系数全零也拒绝，避免悄悄套用错误投影。

当前 OceanSim 仍发布理想零畸变 CameraInfo；本轮没有向正常画面添加虚假畸变。RGB 与距离必须原本像素对齐，本接口不执行异相机配准或距离传感器标定。尚未获得真实相机水下标定数据。

### 实际标定命令

固定舱窗、焦距、对焦和分辨率，采集至少 12 张成功识别棋盘格的水下照片，建议更多且覆盖不同距离、倾角和画面边缘。cols/rows 是内角点数，square-m 是实测格边长。

```bash
python3 scripts/calibrate_underwater_camera.py /path/to/in_water_checkerboards \
  --cols 9 --rows 6 --square-m 0.025 --model plumb_bob \
  --max-view-rms-px 1.5 \
  --output logs/camera_calibration/report.json \
  --vision-output config/semantic/vision_profiles/my_camera.json

python3 scripts/validate_underwater_geometry.py \
  --calibration logs/camera_calibration/report.json \
  --measurements /path/to/independent_lengths.json \
  --output logs/camera_calibration/length_validation.json
```

独立长度 JSON 结构如下，数字仅作格式示例，不是本项目实测：

```json
{
  "depth_type": "ray_range",
  "measurements": [{
    "id": "bar_1",
    "pixels": [[210, 180], [390, 180]],
    "depths_m": [2.0, 2.0],
    "known_length_m": 0.6
  }]
}
```

## 2. 颜色恢复和显示增强

新 calibrated_restore 分别使用 attenuation_rgb、backscatter_rgb、veiling_rgb 描述直接衰减 a、散射增长 b 和背景光 B：

    I_c = J_c exp(-a_c z) + B_c [1-exp(-b_c z)]

先减散射，再做有界逆衰减，最后单独提高亮度和细节，不根据蓝色水池整幅平均值强行白平衡。

- restoration.domain 区分 renderer_ldr 与先线性化 sRGB 的 srgb_linear。当前 OceanSim 在 LDR 缓冲区作用，采用前者。逆 sRGB 曲线不等于真实相机辐射标定，两个数值域的水质参数不能直接共用。
- 只在有依据的距离范围恢复；无效深度、深度不连续、弱透射、扣散射后严重负信号保留原像素。
- 支撑边缘渐变混合，RGB 联合限幅，减少硬切换和逐通道截断偏色。轮廓附近仍可能保留原图蓝边，未宣称边缘伪影完全消除。
- luma_fusion 把曝光分支和细节分支进行多尺度融合，然后同像素 RGB 乘同一标量。其目标是保色提亮，不是估计未知物体的真实颜色。
- neutral_gain_rgb 默认 [1,1,1]，只应由明确中性灰卡标定提供，不能由整幅蓝色场景推断。

### 三种 profile

| 配置 | 参数来源与用途 |
| --- | --- |
| semantic/vision_profiles/calibrated_restore.json | 继承 vision.json 中匹配当前 OceanSim 的已知参数；当前仿真预览推荐。不证明未知水质估计成功 |
| semantic/vision_profiles/oceansim_measured_20261118.json | 蓝管/黄箱历史同帧参考对拟合，约 0.717–3.583 m 适用。近距离红箱大部分在范围外，保留原色 |
| semantic/vision_profiles/luma_fusion.json | 无需水质参数，只做保色亮度融合；不去除散射 |

成对参考拟合采用有界稳健最小二乘和多起点，不读取 metadata 中水质系数。红通道散射贡献太小，绿通道背景光与散射率耦合，均不能可靠分别辨识，已在 [报告](validation/vision_calibration_20261118/color_fit.json)中标记。有效曲线在采样范围内可用，但不能把拟合数值当作真实水体物性已测得。

```bash
OPENBLAS_NUM_THREADS=1 python3 scripts/calibrate_underwater_color.py \
  --train logs/vision_color_fix_20261116/static_pairs/blue_pipe/paired.npz \
          logs/vision_color_fix_20261116/static_pairs/yellow_box/paired.npz \
  --holdout logs/vision_color_fix_20261116/static_pairs/red_box/paired.npz \
  --domain renderer_ldr \
  --output config/semantic/vision_profiles/my_measured_water.json \
  --report logs/my_water_calibration/report.json
```

输入 NPZ 含对齐的 uint8 RGB：rgb/reference，以及米制射线距离 depth；必须匹配曝光、照明和几何。不匹配的空气照片不能直接充当 reference。训练/留出文件及内容哈希不可重叠。导航只加载导出参数，不读取参考图或离线语义真值。

--vision-config 只接受一个 patch；同时使用几何和颜色标定时，将 my_camera.json 的 calibration 对象合入颜色 profile 再传入，重复传参不会自动叠加。

## 3. 验证结果

[完整索引](validation/vision_calibration_20261118/README.md)。参考是 OceanSim 衰减/散射前的同帧渲染，仍含材质、水面和照明，不是空气真值照片。以下为参考中亮度/饱和度足够的目标像素的平均圆周色相差：

| 目标 | 原图 | 旧全图灰世界 | 新已知水质恢复＋亮度融合 |
| --- | ---: | ---: | ---: |
| 蓝管 | 2.92° | 13.04° | 0.96° |
| 黄箱 | 2.70° | 25.54° | 1.16° |
| 红箱 | 7.46° | 1.45° | 0.69° |

- [蓝管对照](validation/vision_calibration_20261118/paired/blue_pipe/comparison.png)
- [黄箱对照](validation/vision_calibration_20261118/paired/yellow_box/comparison.png)
- [红箱对照](validation/vision_calibration_20261118/paired/red_box/comparison.png)

新方法不是所有指标都超过旧 range_preserve：旧方法在理想已知参数下更积极校正边缘，部分色相误差更小；新增保护会保留边缘原色。参考本来暗的背景不会凭空恢复细节。

成对拟合在留出红图 70,904 个符合距离/亮度条件的像素中，未提亮 RGB MAE 从 4.68 降至约 0.47/255。红图只是未用于本轮参数拟合的历史图，以前已经看过，不是新盲测。红箱大部分小于拟合距离下限，目标整体色相几乎未改变，不能用背景改善宣称红箱已恢复。

### 检测

同一冻结 YOLO、置信度 0.45、同类别 IoU≥0.5 一对一匹配；72 张历史图、193 个标注目标：

| 输入 | TP | FP | FN | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原图 | 178 | 3 | 15 | 98.34% | 92.23% |
| 新亮度融合 | 178 | 3 | 15 | 98.34% | 92.23% |

总计数一致不保证逐帧相同，也不能宣称检测提升。该集合没有距离图，未测试 RGB-D 颜色恢复。完整恢复在固定红箱图中仍导致漏检，参考图也漏检。安全 profile 因此保持 detector_source=raw、color_source=raw，新处理用于预览；没有将恢复图强制输入现有检测器。

### 几何

[合成几何图](validation/vision_calibration_20261118/paired/synthetic_geometry.png)：24 组已知角点投影、噪声和一个异常视图。异常被报告剔除，留出角点最大 RMS 0.095 px，独立合成端点长度平均相对误差 0.044%。人为添加 12% 焦距误差并忽略畸变的故障对照误差约 7.09%，不是当前相机原始误差。真实水下棋盘格、独立长度与舱窗折射数据未采集，不能将这些合成精度作为实测精度。

### Isaac Sim 回归

[蓝管导航轨迹](validation/vision_calibration_20261118/blue_safe_preview/trajectory.png)：真实 Isaac Sim、OceanSim 相机、EGO 和部件水动力，开启已知水质 calibrated_restore；本轮为规则策略，未调用 Qwen/DeepSeek。

- 起初未检出目标，扫描确认后接近，完成视觉/距离/朝向/低速保持验证。
- 26.5 s，航程 0.811 m，133 帧，无接触报告，离线审核通过；设定 1 m，最终水平表面距离约 1.139 m，在原完成容差内。
- 检测输入逐数组等于几何对齐原图，预览与检测图不同。采样前端耗时中位数约 83 ms，是本次机器结果，不是实时保证。
- 本轮未做人工 GUI 验收、未重新测试 Qwen，也不声称导航更快。

## 4. 运行查看

```bash
cd /home/ache/Coding/rov_navigation
python3 scripts/run_semantic_trial.py \
  --gui --policy rule \
  --task-config config/semantic/meeting/blue.json \
  --scene-file scenes/pool_platform_semantic_blue_search.usda \
  --vision-config config/semantic/vision_profiles/calibrated_restore.json \
  --domain 183 \
  --output "logs/vision_demo_$(date +%Y%m%d_%H%M%S)"
```

另一个终端：

```bash
ROS_DOMAIN_ID=183 bash scripts/start_semantic_debug.sh
```

上方为同帧处理预览，下方为实际检测输入和 YOLO 框。第三人称水面不会因视觉前端改变。使用真实 Qwen 可将 --policy rule 改为 --policy qwen --env-file .env.semantic；本轮仅验证了规则链路。

latest_sensor.npz 和有框的周期 diagnostics/sensor_*.npz 保存原始、几何校正、检测及预览图。vision 事件包含标定来源、深度约定、恢复支撑率、数值域和耗时，manifest 包含新光学模块哈希。

## 5. 调参入口

集中在 config/semantic/vision.json，推荐复制 profile 部分覆盖，不改历史运行快照。

| 参数 | 默认 | 作用 |
| --- | --- | --- |
| calibration | null | 显式经验标定，空值用 CameraInfo |
| input_depth_type | ray_range | 实际输入为光轴 Z 时才改 optical_z |
| attenuation_rgb / backscatter_rgb / veiling_rgb | 当前渲染参数 | 水质响应，须匹配成像条件 |
| restoration.domain | renderer_ldr | 切换数值域需重新标定 |
| restoration.range_m | [0.08,8] | 有依据的恢复范围，拟合 profile 更窄 |
| restoration.blend | 1 | 恢复混合强度，0 保留原像素 |
| restoration.edge_guard_px | 1 | 深度边缘邻域半径 |
| restoration.edge_guard_m / edge_guard_relative | 0.08 / 0.06 | 深度不连续阈值，取较大者 |
| restoration.support_fade_px | 3 | 支撑边界向内混合宽度 |
| min_transmission / restoration.transmission_fade | 0.25 / 0.1 | 弱透射回退和渐变 |
| restoration.negative_tolerance | 0.015 | 扣散射后负信号容限 |
| max_gain | 2 | 逆衰减增益上限 |
| preview_gamma / preview_max_gain | 0.8 / 2 | 显示提亮，不是水质系数 |
| luma_fusion.levels / sigma_px / detail_strength | 3 / 1.2 / 0.3 | 金字塔层数、模糊尺度及细节强度 |
| detector_source / color_source | 安全 profile 都为 raw | 识别与预览分别控制 |

后续若希望恢复图直接改善识别，需要更广距离/水质参考采集和处理一致的独立检测训练/验证，不能仅凭预览更鲜艳作结论。
