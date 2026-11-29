# Highbay 浮标检测初步对照（2026-11-28）

在 Highbay 中添加两种静态浮标代理模型、瓶子，并保留管子与箱子作已知类别对照。使用 Isaac RTX 和实际 OceanSim UW_Camera 采集图像后，对冻结的项目 YOLO11n 和 Ultralytics 发布的 YOLO-Worldv2-S 做同帧离线推理。本次完成感知测试，导航闭环尚未接入新类别。

后续失败诊断、多照明训练、旧样本回放和新种子留出结果见 [11 月 29 日迭代报告](../buoy_iteration_20261129/README.md)。本页保留首轮冻结权重的实验口径。

## 采集与评价

- 每组 15 个相机视角，包括 9 个含浮标视角、6 个移除浮标的负例视角。相机距布置中心的水平半径为 1、2、3 m，含正视、斜视与仰视。具体物体距离见标注。
- 每个正例视角有两个浮标，共 18 个可见浮标实例。瓶子、管子和箱子每组各 15 个可见实例。分辨率为 640×360。
- 各视角保存水下图和同帧光学处理前渲染参考图。后者保留水面、反射与灯光，不是空气中重新拍摄的图像。
- 三组照明分别为关闭 ROV 后仅保留环境光的 `capture`，新增 250 强度球灯的 `capture_lit_v2`，以及 10000 强度的 `capture_bright`。250 的画面仍偏暗，10000 是观察首轮结果后追加的亮度诊断。强度是 USD 渲染数值。
- 标注由 instance segmentation 的物体可见像素生成，至少 35 像素计为可见实例。物体位置和标签仅进入离线评价。水面反射中的物体影像没有计为独立真值，反射上的预测框会计入未匹配预测。
- 同一组图像输入两款模型。推理最低置信度为 0.05，NMS IoU 为 0.45，报告 0.10、0.25、0.45 三个工作点。按同类别、IoU≥0.5 一对一匹配，不把任意包围框直接计为正确识别。
- 另外统计忽略类别的定位匹配和错误类别匹配，保留原始类别，不将 pipe/box 改名为 buoy。

## 权重与提示词

项目权重是 `artifacts/detectors/hardening_20261116/best.onnx`，YOLO11n，仅含 pipe/box。YOLO-World 使用 Ultralytics 发行文件 `yolov8s-worldv2.pt`，文件位于 `logs/buoy_models/`。它是 YOLO-Worldv2 的 small 实现，本轮没有评估论文作者仓库的另一份 checkpoint。

两组提示词均完整保存于 sources.json。第一组为 `buoy, pipe, box, bottle`。第二组为 `a floating buoy, a mooring buoy, a fishing float, a pipe, a box, a bottle`，前三项映射为 buoy。两组单独报告，未从逐帧结果选取最佳提示词。

## 初步结果

下表为水下图、置信度 0.25、IoU≥0.5 的正确类别匹配数。分母为可见真值实例数量，不能作为独立场景成功率。

| 照明 | 模型/提示词 | 浮标 | 瓶子 | 管子 | 箱子 |
| --- | --- | --- | --- | --- | --- |
| 环境光 | 项目 YOLO11n | 0/18 | 0/15 | 15/15 | 15/15 |
| 环境光 | World 简短名词 | 0/18 | 4/15 | 0/15 | 0/15 |
| 环境光 | World 描述词 | 0/18 | 0/15 | 0/15 | 0/15 |
| 球灯 250 | 项目 YOLO11n | 0/18 | 0/15 | 15/15 | 15/15 |
| 球灯 250 | World 简短名词 | 0/18 | 4/15 | 0/15 | 0/15 |
| 球灯 250 | World 描述词 | 0/18 | 0/15 | 0/15 | 0/15 |
| 球灯 10000 | 项目 YOLO11n | 0/18 | 0/15 | 15/15 | 15/15 |
| 球灯 10000 | World 简短名词 | 0/18 | 9/15 | 0/15 | 0/15 |
| 球灯 10000 | World 描述词 | 0/18 | 0/15 | 0/15 | 0/15 |

项目 YOLO11n 在亮度诊断组的 18 个浮标实例中，有 11 个被任意类别框正确定位，但类别错误。该组同时有 12 个未匹配 pipe 预测和 3 个未匹配 box 预测。其已知类别表现与训练分布有关，buoy 和 bottle 不在输出类别表中。

World 简短名词组在球灯 10000、置信度 0.10 下检出瓶子 13/15、箱子 3/15，浮标仍为 0/18，同时出现 6 个未匹配 buoy 预测，其中 1 个位于无浮标视角。降低阈值没有获得正确浮标匹配。该照明下的处理前参考图也未得到浮标正确匹配，因而现有数据不足以把失败单独归因于 OceanSim 颜色退化。

## 图像与原始证据

- [环境光检测叠加](evaluation/capture_comparison.png)
- [250 球灯检测叠加](evaluation/capture_lit_v2_comparison.png)
- [10000 球灯检测叠加](evaluation_bright/capture_bright_comparison.png)
- [亮度诊断水下原图](capture_bright/underwater_2m.png)和[同帧渲染参考](capture_bright/reference_2m.png)
- [前两组完整指标](evaluation/metrics.json)和[亮度诊断完整指标](evaluation_bright/metrics.json)，含各阈值、分类别匹配、距离分组和 CPU 延迟。
- 两个 evaluation 子目录中的 sources.json 记录输入帧、权重和评价代码 SHA256、依赖版本及提示词。逐帧预测保存在 `logs/buoy_detection_20261128/{evaluation,evaluation_bright}/predictions.json`。
- 采集的完整图像、session USD 和标注位于 `logs/buoy_detection_20261128/`。`capture_lit` 是首次补灯时的中断采集目录，没有完整标注，未参与统计。

## 解释与限制

当前实测支持在同帧上观察到项目权重的未知物体误分类，以及 World 提示词、照明改变时的检出变化。浮标零正确匹配只覆盖本次 small checkpoint、两组提示词和两个程序化外形。

浮标由球体、圆柱和色带构成，缺少实物纹理、系绳、复杂材质和自然场景背景。它们是静态布置，没有模拟浮漂随水流运动。标注是可见物体框，水面反射可能产生额外未匹配框。只有一个物体布局和有限固定视角，视角之间相关，无法推断实池识别率。

YOLO11n 是水下定制的双类别 nano，World 是通用预训练 small，两者的训练数据、类别范围和容量不同。这轮检验冻结系统在新增物体上的行为，不提供控制训练数据后的架构优劣结论。CPU 计时使用同机两线程，但 ONNX Runtime 与 PyTorch 执行后端不同，不能据此直接推断板载速度差。

本次相机使用理想针孔和渲染距离，未验证实际相机折射、噪声、测距稳定性、多帧目标确认或导航停靠。正式导航检测器仍由原有配置选择。

## 复现

以下从项目根目录执行。每个输出目录必须使用新名称。采集先结束，再做离线推理。

```bash
/home/ache/isaac-sim/python.sh -u scripts/capture_buoy_detection.py \
  --lamp-intensity 250 --output logs/NEW_BUOY_CAPTURE

YOLO_CONFIG_DIR="$PWD/logs/buoy_models/ultralytics" \
PYTHONPATH="$PWD/scripts:$PWD/.venv/semantic_packages:/home/ache/isaac-sim/exts/omni.isaac.ml_archive/pip_prebundle" \
  /home/ache/isaac-sim/python.sh -u scripts/evaluate_buoy_detection.py \
  --captures logs/NEW_BUOY_CAPTURE --output logs/NEW_BUOY_EVALUATION
```

模型需要 Ultralytics 及 CLIP 文本编码器。本机已加载并运行，文件缓存于 `logs/buoy_models/`。首次模型探针曾触发 Ultralytics 自动安装 CLIP，并下载文本编码器。该依赖变化属于本机环境，未写入导航源码。
