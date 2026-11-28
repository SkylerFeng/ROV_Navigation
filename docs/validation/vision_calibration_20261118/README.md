# 水下标定与颜色恢复验证

[完整实现、限制、启动命令与调参表](../../underwater_calibration_color_20261118.md)。本目录保留本轮结果，不覆盖 11 月 16 日资料。

- [蓝管](paired/blue_pipe/comparison.png)、[黄箱](paired/yellow_box/comparison.png)、[红箱](paired/red_box/comparison.png)：同帧原图、旧灰世界、旧恢复、新已知参数恢复/预览、拟合恢复/预览和光学退化前参考。
- [颜色拟合报告](color_fit.json)：蓝/黄历史帧拟合、红历史帧留出，R/G 散射参数不能可靠分别辨识，仅约 0.717–3.583 m 适用，不是盲测。
- [逐图指标](paired/paired_metrics.json)、[数据和代码校验值](paired/paired_sources.json)：参考仍含材质、水面和照明，不是空气真值；掩码仅离线评估。
- [72 张图检测对照](detection_ablation/metrics.csv)：原图与亮度融合均 TP178/FP3/FN15；无距离图，不是完整恢复测试，不证明检测提升。
- [合成几何图](paired/synthetic_geometry.png)、[标定诊断](paired/synthetic_camera_calibration.json)、[独立合成长度验证](paired/synthetic_length_validation.json)：不是实测水下精度。
- [Isaac 导航轨迹](blue_safe_preview/trajectory.png)、[审核](blue_safe_preview/audit.json)、[原图](blue_safe_preview/last_camera_raw.png)、[处理预览](blue_safe_preview/last_processed_preview.png)、[YOLO 检测](blue_safe_preview/latest_detection.jpg)：规则策略，26.5 s、0.811 m、无接触、审核通过。

安全 profile 保持原图检测与颜色定位。完整恢复的固定红箱帧仍漏检，因此不能把显示改善宣称为识别改善。本轮未重跑 Qwen、未人工验收 GUI，也未提交 GitHub。

原始导航：logs/vision_calibration_20261118/blue_safe_preview/；原始参考对：logs/vision_color_fix_20261116/static_pairs/。本目录保存图像、指标、配置和事件用于审核。
