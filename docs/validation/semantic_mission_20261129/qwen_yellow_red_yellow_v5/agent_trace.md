# 连续任务实际时间线

| 仿真秒 | 段 | 事件 | 动作或结果 |
| ---: | ---: | --- | --- |
| 0.300 | 1 | mission_stage_started | yellow pipe |
| 1.700 | 1 | decision | scan initial_scan |
| 10.633 | 1 | agent_tool_result | SUCCEEDED / target_observed |
| 11.700 | 1 | decision | approach target_visible |
| 20.600 | 1 | agent_tool_result | ABORTED / category_conflict_reobserve |
| 21.700 | 1 | decision | scan reobserve_conflict |
| 36.900 | 1 | agent_tool_result | SUCCEEDED / scan_completed |
| 38.100 | 1 | decision | explore search_unseen_area |
| 58.100 | 1 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 59.100 | 1 | decision | scan search_unseen_area |
| 81.500 | 1 | agent_tool_result | SUCCEEDED / scan_completed |
| 83.500 | 1 | decision | approach target_visible |
| 91.400 | 1 | agent_tool_result | SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 91.400 | 1 | mission_stage_completed | step_01 / SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 92.533 | 2 | mission_stage_started | red box |
| 93.500 | 2 | decision | scan search_unseen_area |
| 107.900 | 2 | mission_scan_sector_completed | remaining=2 |
| 107.900 | 2 | agent_tool_result | SUCCEEDED / mission_transition_scan_next_sector |
| 108.900 | 2 | decision | scan scan_incomplete |
| 124.300 | 2 | mission_scan_sector_completed | remaining=1 |
| 124.300 | 2 | agent_tool_result | SUCCEEDED / mission_transition_scan_next_sector |
| 125.500 | 2 | decision | scan scan_unseen_area |
| 141.200 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 142.300 | 2 | decision | explore search_unseen_area |
| 164.700 | 2 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 165.900 | 2 | decision | scan scan_incomplete |
| 188.700 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 189.700 | 2 | decision | explore search_unseen_area |
| 264.700 | 2 | agent_tool_result | TIMEOUT / action_timeout |
| 266.100 | 2 | decision | explore search_unseen_area |
| 280.100 | 2 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 281.100 | 2 | decision | scan scan_completed_false |
| 302.000 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 303.300 | 2 | decision | explore search_unseen_area |
| 341.900 | 2 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 342.900 | 2 | decision | scan scan_unseen_area |
| 363.200 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 364.300 | 2 | decision | explore search_unseen_area |
| 390.800 | 2 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 391.900 | 2 | decision | scan scan_unseen_area |
| 410.300 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 411.900 | 2 | decision | explore search_unseen_area |
| 435.500 | 2 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 436.700 | 2 | decision | scan scan_unseen_area |
| 456.200 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 457.700 | 2 | decision | explore search_unseen_area |
| 486.300 | 2 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 487.900 | 2 | decision | scan scan_incomplete |
| 508.900 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 510.300 | 2 | decision | explore search_unseen_area |
| 512.600 | 2 | agent_tool_result | FAILED / task_timeout |
| 512.600 | 2 | mission_stage_completed | step_02 / FAILED / task_timeout |
| 512.600 | 2 | result | FAILED / task_timeout |
