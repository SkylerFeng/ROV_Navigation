# 连续任务实际时间线

| 仿真秒 | 段 | 事件 | 动作或结果 |
| ---: | ---: | --- | --- |
| 0.300 | 1 | mission_stage_started | yellow pipe |
| 1.500 | 1 | decision | scan initial_scan_required |
| 10.633 | 1 | agent_tool_result | SUCCEEDED / target_observed |
| 11.600 | 1 | decision | approach target_visible |
| 21.200 | 1 | agent_tool_result | ABORTED / category_conflict_reobserve |
| 22.300 | 1 | decision | scan reobserve_conflict |
| 37.400 | 1 | agent_tool_result | SUCCEEDED / scan_completed |
| 38.300 | 1 | decision | explore search_unseen_area |
| 59.100 | 1 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 60.100 | 1 | decision | scan search_unseen_area |
| 82.300 | 1 | agent_tool_result | SUCCEEDED / scan_completed |
| 84.900 | 1 | decision | approach target_visible |
| 90.800 | 1 | agent_tool_result | SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 90.800 | 1 | mission_stage_completed | step_01 / SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 91.800 | 2 | mission_stage_started | red box |
| 93.100 | 2 | decision | scan search_unseen_area |
| 107.500 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 108.900 | 2 | decision | explore search_unseen_area |
| 134.700 | 2 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 135.900 | 2 | decision | scan scan_incomplete |
| 157.500 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 159.100 | 2 | decision | explore search_unseen_area |
| 228.900 | 2 | navigation_no_progress |   |
| 228.900 | 2 | agent_tool_result | FAILED / no_progress_choose_another_viewpoint |
| 230.300 | 2 | decision | explore search_unseen_area |
| 274.300 | 2 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 275.900 | 2 | decision | scan search_unseen_area |
| 291.900 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 293.300 | 2 | decision | explore search_unseen_area |
| 334.000 | 2 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 335.100 | 2 | decision | scan scan_incomplete |
| 355.800 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 357.100 | 2 | decision | explore search_unseen_area |
| 403.800 | 2 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 405.100 | 2 | decision | scan search_unseen_area |
| 425.400 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 428.300 | 2 | decision | explore search_unseen_area |
| 457.300 | 2 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 458.700 | 2 | decision | scan scan_unseen_area |
| 479.000 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 480.433 | 2 | decision | explore search_unseen_area |
| 511.800 | 2 | agent_tool_result | FAILED / task_timeout |
| 511.800 | 2 | mission_stage_completed | step_02 / FAILED / task_timeout |
| 511.800 | 2 | result | FAILED / task_timeout |
