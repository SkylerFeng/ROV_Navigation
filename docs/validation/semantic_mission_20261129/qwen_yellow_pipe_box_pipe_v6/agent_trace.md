# 连续任务实际时间线

| 仿真秒 | 段 | 事件 | 动作或结果 |
| ---: | ---: | --- | --- |
| 0.300 | 1 | mission_stage_started | yellow pipe |
| 1.500 | 1 | decision | scan initial_scan_required |
| 10.633 | 1 | agent_tool_result | SUCCEEDED / target_observed |
| 11.900 | 1 | decision | approach target_visible |
| 21.600 | 1 | agent_tool_result | ABORTED / category_conflict_reobserve |
| 22.900 | 1 | decision | scan rescan_for_target |
| 38.000 | 1 | agent_tool_result | SUCCEEDED / scan_completed |
| 39.100 | 1 | decision | explore search_unseen_area |
| 60.100 | 1 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 61.100 | 1 | decision | scan search_unseen_area |
| 83.500 | 1 | agent_tool_result | SUCCEEDED / scan_completed |
| 85.700 | 1 | decision | approach target_visible |
| 93.600 | 1 | agent_tool_result | SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 93.600 | 1 | mission_stage_completed | step_01 / SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 94.700 | 2 | mission_stage_started | yellow box |
| 95.900 | 2 | decision | scan scan_not_completed |
| 98.733 | 2 | agent_tool_result | SUCCEEDED / target_observed |
| 99.900 | 2 | decision | approach target_visible |
| 131.500 | 2 | agent_tool_result | SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 131.500 | 2 | mission_stage_completed | step_02 / SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 132.500 | 3 | mission_stage_started | yellow pipe |
| 134.100 | 3 | decision | scan scan_not_completed |
| 144.500 | 3 | agent_tool_result | SUCCEEDED / target_observed |
| 145.900 | 3 | decision | approach target_visible |
| 152.300 | 3 | agent_tool_result | SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 152.300 | 3 | mission_stage_completed | step_03 / SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 152.300 | 3 | result | SUCCEEDED / all_mission_stages_verified |
