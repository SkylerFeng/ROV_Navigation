"""Mission hooks retaining the planner, map, physics and detector."""
import copy
import json
import math
import shutil
import uuid

import numpy as np

from semantic_mission import stage_task, stage_agent, invalidate_confirmation


def save_progress(node):
    path=node.args.output/'mission_progress.json'
    temporary=path.with_suffix('.tmp.json')
    temporary.write_text(json.dumps(node.mission.summary(),ensure_ascii=False,indent=2))
    temporary.replace(path)


def complete_stage(node,status,reason):
    mission=node.mission
    evidence=copy.deepcopy(getattr(node,'latest_verification',{})) if status=='SUCCEEDED' else {}
    if status=='SUCCEEDED':
        if (not evidence.get('verified') or evidence.get('verified_at_s')!=node.now() or
            evidence.get('category')!=node.cfg['category'] or evidence.get('color')!=node.cfg['color'] or
            evidence.get('observation_time_s',-math.inf)<mission.stage_started or
            evidence.get('hold_elapsed_s',0)<node.cfg['hold_seconds']):
            status='FAILED';reason='mission_stage_missing_fresh_completion_evidence';evidence={}
    if getattr(node,'agent',None):node.agent_complete(status,reason)
    step_index=mission.index+1
    result=mission.complete(status,reason,node.now(),evidence)
    result.update(task_id=node.task_id,task=copy.deepcopy(node.cfg),
                  llm_calls=node.llm_calls-getattr(node,'stage_llm_start',0),
                  frames=node.frames-getattr(node,'stage_frame_start',0))
    mission.results[-1]=copy.deepcopy(result)
    directory=node.args.output/'stages'/('{:02d}_{}'.format(step_index,result['step_id']))
    directory.mkdir(parents=True,exist_ok=False)
    (directory/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    if getattr(node,'agent',None):
        (directory/'agent_memory.json').write_text(json.dumps(node.agent.summary(),ensure_ascii=False,indent=2))
    for filename in ('latest_detection.jpg','latest_sensor.npz','verification_sensor.npz'):
        if (node.args.output/filename).exists():shutil.copy2(node.args.output/filename,directory/filename)
    np.savez_compressed(directory/'map.npz',free=node.grid.free,occupied=node.grid.occupied,
                        inspected=node.grid.inspected,origin=node.grid.origin,res=node.grid.res)
    node.record('mission_stage_completed',{'mission_step':step_index,'mission_step_id':result['step_id'],
        'stage':result,'remaining_steps':len(mission.config['steps'])-len(mission.results)})
    save_progress(node)
    if mission.status!='TRANSITION':return False
    if node.future is not None:
        node.future.cancel();node.future=None
    node.pending_observation=None;node.active=None;node.target_anchor=None
    node.transition_started=node.now();node.mode='MISSION_TRANSITION'
    position=node.odom.pose.pose.position;q=node.odom.pose.pose.orientation
    yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
    node.hold([position.x,position.y,position.z],yaw)
    node.last_result='mission_stage_verified_hold_before_next'
    return True


def advance_stage(node,position,yaw):
    elapsed=node.now()-node.transition_started
    speed=math.sqrt(sum(getattr(node.odom.twist.twist.linear,a)**2 for a in 'xyz'))
    if elapsed>node.cfg['action_timeout_sim_s']:
        node.finish('FAILED','mission_transition_not_settled');return
    if elapsed<node.mission.config['transition_hold_s'] or speed>=node.cfg['max_speed_at_completion']:
        return
    from semantic_agent import TaskAgent
    mission=node.mission
    mission.begin_next(node.now())
    node.cfg=stage_task(node.base_task,mission.step)
    cfg=stage_agent(node.base_agent,mission.step,node.args.regions_config)
    node.agent=TaskAgent(cfg) if cfg['enabled'] else None
    remembered=[o for o in node.memory.objects.values() if o['category']==node.cfg['category'] and
                o['color']==node.cfg['color'] and not o.get('category_conflict') and
                o.get('class_lock')==node.cfg['category'] and 0<=node.now()-o['last_seen']<=300.]
    node.grid.inspected[:]=False
    node.grid.scan_positions.clear();node.grid.visits.clear()
    invalidate_confirmation(node.memory)
    node.task_id=uuid.uuid4().hex[:12]
    node.active=None;node.future=None;node.pending_observation=None
    node.target_anchor=None;node.target_seen=-math.inf
    node.recovery_attempts=0;node.recovery_until=-math.inf;node.cooldown_until=-math.inf
    node.failed_approaches=[];node.failed_explores=[]
    node.scan_completed=False;node.scan_accum=0.;node.previous_yaw=None
    node.scans_at_viewpoint=0;node.next_scan_center=None;node.scan_direction=-1.
    node.mission_scan_sectors_remaining=max(1,int(math.ceil(360./node.runtime['scan']['sweep_deg'])))
    if remembered:
        target=max(remembered,key=lambda o:o['last_seen'])['surface_world']
        node.next_scan_center=math.atan2(target[1]-position[1],target[0]-position[0])
    node.verified_since=None;node.verification_aligned_at=None;node.latest_verification={}
    node.last_verify_log=-math.inf;node.llm_errors=0;node.debug_decision=None
    node.stage_llm_start=node.llm_calls;node.stage_frame_start=node.frames
    node.hold(position,yaw);node.mode='READY';node.action_started=node.now()
    node.last_result='mission_next_target_requires_fresh_observation'
    node.record('mission_stage_started',{'target':mission.step,'task_id':node.task_id,
        'position':position,'retained_map_free_cells':int(node.grid.free.sum()),
        'retained_map_occupied_cells':int(node.grid.occupied.sum()),
        'retained_landmark_count':len(node.memory.objects),
        'confirmation_reset':True,'target_coverage_reset':True})
    save_progress(node)
