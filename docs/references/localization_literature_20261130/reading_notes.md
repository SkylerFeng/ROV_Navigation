# 阅读记录

主分析见[定位文献比较](../../localization_literature_review_20261130.md)。本目录只存阅读摘要与来源哈希；下载原文和HTTP响应在 `logs/localization_literature_20261130/`。未编译或运行第三方代码，未执行README安装命令。

- OpenVINS：ICRA2020；论文数据来自通用视觉惯性基准，ROS2/Humble可用性来自当前源码，二者分开。
- U-VIP-SLAM：2023在线、2024卷期；已读压力前后投影及初始化和实验。表1的VIP在考古02/04失败，非全序列成功；AQUALOC实验相似对齐，EuRoC压力为合成。
- MSCKF-DVIO：IROS2023，BlueROV2冰下200米/20分钟；X-Y误差按作者表2定义，SfM与方向/尺度对齐不能作独立全局真值。DVL波束深度增强需要和相机视场重叠。
- AQUA-SLAM：TRO2025，Tank多次实验与北海部署；水池标记GT覆盖不完整，海上COLMAP仅参考；README列长序列并发崩溃。
- SVIn2：读取IROS2019/arXivv3；水下主要定性，不能混用EuRoC数字。继任ROS2主分支暂禁声呐/深度，Ubuntu24.04/Jazzy；本项目为Humble。
- AQUALOC：参考轨迹为离线SfM并用压力缩放，不能把它当独立完美GT验证压力融合的全部尺度误差。

以上源码阅读为定向接口/机制核对，非全仓审计或可运行性证明。
