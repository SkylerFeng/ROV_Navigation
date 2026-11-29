# 连续任务实际时间线

| 仿真秒 | 段 | 事件 | 动作或结果 |
| ---: | ---: | --- | --- |
| 0.300 | 1 | mission_stage_started | yellow pipe |
| 0.300 | 1 | decision | scan observe_unknown |
| 9.900 | 1 | agent_tool_result | SUCCEEDED / target_observed |
| 10.000 | 1 | decision | approach confirmed_target |
| 27.400 | 1 | agent_tool_result | ABORTED / category_conflict_reobserve |
| 27.500 | 1 | decision | scan observe_unknown |
| 41.900 | 1 | agent_tool_result | SUCCEEDED / scan_completed |
| 42.000 | 1 | decision | explore explore_frontier |
| 70.300 | 1 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 70.467 | 1 | decision | scan observe_unknown |
| 92.700 | 1 | agent_tool_result | SUCCEEDED / scan_completed |
| 92.800 | 1 | decision | explore explore_frontier |
| 103.700 | 1 | agent_tool_result | ABORTED / target_observed_while_exploring |
| 103.900 | 1 | decision | approach confirmed_target |
| 117.100 | 1 | agent_tool_result | SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 117.100 | 2 | mission_stage_completed | A_yellow_pipe / SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 118.100 | 2 | mission_stage_started | red box |
| 118.200 | 2 | decision | scan observe_unknown |
| 132.700 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 132.800 | 2 | decision | explore explore_frontier |
| 161.700 | 2 | agent_tool_result | SUCCEEDED / exploration_waypoint_reached |
| 161.800 | 2 | decision | scan observe_unknown |
| 177.300 | 2 | agent_tool_result | SUCCEEDED / scan_completed |
| 177.400 | 2 | decision | explore explore_frontier |
| 194.900 | 2 | agent_tool_result | ABORTED / target_observed_while_exploring |
| 195.133 | 2 | decision | approach confirmed_target |
| 203.100 | 2 | agent_tool_result | SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 203.100 | 2 | mission_stage_completed | B_red_box / SUCCEEDED / visual_identity_range_heading_and_hold_verified |
| 203.100 | 2 | result | SUCCEEDED / all_mission_stages_verified |
