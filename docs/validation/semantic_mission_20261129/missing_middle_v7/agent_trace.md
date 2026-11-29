# 连续任务实际时间线

| 仿真秒 | 段 | 事件 | 动作或结果 |
| ---: | ---: | --- | --- |
| 0.300 | 1 | mission_stage_started | yellow pipe |
| 0.300 | 1 | decision | scan observe_unknown |
| 9.900 | 1 | agent_tool_result | SUCCEEDED / target_observed |
| 10.000 | 1 | decision | approach confirmed_target |
| 20.200 | 1 | agent_tool_result | SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 20.200 | 1 | mission_stage_completed | A_yellow_pipe / SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 21.200 | 2 | mission_stage_started | blue box |
| 21.300 | 2 | decision | scan observe_unknown |
| 35.900 | 2 | mission_scan_sector_completed | remaining=2 |
| 35.900 | 2 | agent_tool_result | SUCCEEDED / mission_transition_scan_next_sector |
| 36.000 | 2 | decision | scan observe_unknown |
| 36.233 | 2 | agent_tool_result | FAILED / task_timeout |
| 36.233 | 2 | mission_stage_completed | B_missing_blue_box / FAILED / task_timeout |
| 36.233 | 2 | result | FAILED / task_timeout |
