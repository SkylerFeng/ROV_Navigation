# 光照下的标定与颜色恢复验证

实验日期：2026-11-18。[完整中文结论](../../lit_calibration_color_20261118.md)。本轮是静态视觉/标定测试，不是新的 LLM 导航基准。

## 优先查看

1. [中档补光颜色对照](color/medium_overview.png)：每行一个目标，依次为水下原图、已知参数恢复、恢复并提亮、同帧光学退化前参考。
2. [棋盘格检测对照](geometry/checkerboard_overview.png)：原灯与补光下的实际渲染棋盘格及检测角点。
3. [颜色详细指标](color/target_metrics.csv)、[完整颜色 JSON](color/metrics.json)。
4. [几何完整指标](geometry/metrics.json)、[采集配置](geometry/capture_metadata.json)。

最终评估：原灯原图 3/24 个视角检出完整棋盘格，450/盏双灯原图 13/24；灰度 CLAHE 分别 18/24、21/24。RGB→灰度步骤统一由 cvtColor 完成。早期快速读取灰度的统计与此略有差别，不混用。

同 18 个候选视角、同四张留出视图，CLAHE 标定的最差独立角点 RMS 为原灯 0.253 px、补光 0.191 px；原灯训练剔除一张，补光未剔除。当前针孔相机零畸变，不能视为真实水下舱窗折射标定。补光原图独立射线距离尺度检查平均相对误差约 0.132%，使用干净仿真距离，非真实相机测量精度。

颜色实验 15 个源帧、七种方法共 105 项。已知参数恢复减少整目标参考颜色误差，但红箱处理后 YOLO 漏检；保留原图识别路由。新拟合的红箱目标距离支撑仅 4.32%，背景留出改善不代表红箱主体改善。

## 文件结构

- color/{blue_pipe,yellow_box,red_box}/{off,scene,low,medium,high}/：各方法图和拼图。
- color/medium_fit_profile.json：仅离线候选，有效距离约 0.717–3.584 m；未安装为默认。
- color/medium_fit_report.json：训练/留出源、不可辨识警告。
- geometry/{scene,medium}/{raw,clahe_gray,known_restore,known_preview,reference}/：24 个视角的角点叠加图；满足视角数量要求时保存 calibration.json、length_validation.json。
- geometry/{scene,medium}_common_calibration.json：同候选视角、同留出视图的对照拟合。
- color/sources.json、geometry/sources.json：输入及实现哈希。
- regression_tests.log：34 项视觉/配置回归；capture.log、color_evaluation.log、geometry_evaluation.log 为本轮运行记录。

原始 NPZ 留在 logs/，受仓库既有忽略规则管理；文档保留最终图、指标和来源哈希。重跑采集需使用新的输出目录，避免覆盖既有证据。

## 复现

以下从项目根目录执行。颜色评价复用已完成的上一轮固定视角补光采集；几何采集只改内存 session layer，不保存源场景。

```bash
cd /home/ache/Coding/rov_navigation

PYTHONPATH="$PWD/.venv/semantic_ros:$PWD/scripts" python3 scripts/evaluate_lit_color.py \
  --source logs/rov_lighting_20261118 \
  --output logs/lit_color_recheck

/home/ache/isaac-sim/python.sh scripts/capture_lit_checkerboard.py \
  --scene scenes/pool_platform_semantic_blue_search.usda \
  --output logs/lit_checkerboard_recheck

PYTHONPATH="$PWD/scripts" python3 scripts/evaluate_lit_checkerboard.py \
  --source logs/lit_checkerboard_recheck \
  --output logs/lit_geometry_recheck
```

同帧参考包含场景照明和材质；未模拟舱窗折射及灯到目标水路的体积散射。未知光照/水质、真实相机以及完整导航效果均需进一步独立验证。
