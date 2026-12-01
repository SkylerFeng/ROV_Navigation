"""Offline ordered-mission audit; truth labels never enter runtime navigation."""
import argparse
import json
import math
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[1]


def contact_evidence(contacts):
    if not contacts:return 'no_reports'
    if all(c.get('min_separation_m',-1)>0 and c.get('max_impulse_norm',0)==0 for c in contacts):
        return 'positive_separation_zero_impulse_only'
    if any(c.get('min_separation_m',1)<0 or c.get('max_impulse_norm',0)>0 for c in contacts):
        return 'penetration_or_impulse_recorded'
    return 'insufficient_separation_evidence'


def local_point(point,target):
    delta=np.asarray(point)-target['position'];angle=math.radians(target.get('yaw',0))
    c,s=math.cos(angle),math.sin(angle)
    return np.array([c*delta[0]+s*delta[1],-s*delta[0]+c*delta[1],delta[2]])


def surface_error(point,target):
    p=local_point(point,target)
    if target['category']=='box':
        q=np.abs(p)-.19
        return abs(float(np.linalg.norm(np.maximum(q,0))+min(max(q),0)))
    r=math.hypot(p[1],p[2])
    if abs(p[0])<=.325:
        return min(abs(r-.13),abs(r-.09),math.hypot(.325-abs(p[0]),max(.09-r,0,r-.13)))
    return math.hypot(abs(p[0])-.325,max(.09-r,0,r-.13))


def surface_distance_xy(point,target):
    p=local_point(point,target)
    half=np.array([.19,.19]) if target['category']=='box' else np.array([.325,.13])
    return float(np.linalg.norm(np.maximum(np.abs(p[:2])-half,0)))


def analyze(directory,output):
    required=['semantic/result.json','semantic/map.npz','semantic/events.jsonl',
              'config/mission.json','sim/run.json','manifest.json']
    missing=[name for name in required if not (directory/name).is_file()]
    if missing:raise ValueError('Incomplete mission; missing '+', '.join(missing))
    result=json.loads((directory/'semantic/result.json').read_text())
    if 'mission' not in result:raise ValueError('Not a multi-stage mission')
    mission=result['mission'];config=json.loads((directory/'config/mission.json').read_text())
    runtime_file=directory/'config/runtime.json'
    if runtime_file.exists():runtime=json.loads(runtime_file.read_text())
    else:
        from semantic_config import load_runtime
        runtime=load_runtime()
    events=[json.loads(line) for line in (directory/'semantic/events.jsonl').read_text().splitlines()]
    run=json.loads((directory/'sim/run.json').read_text())
    scene=Path(json.loads((directory/'manifest.json').read_text())['scene']).stem
    truth_path=ROOT/'scenes'/(scene+'.truth.json')
    if not truth_path.exists():
        if scene!='pool_platform_semantic':raise ValueError('Explicit scene truth labels required for mission audit')
        truth_path=ROOT/'config/semantic/evaluation_scene.json'
    truth=json.loads(truth_path.read_text())['objects']
    estimated=bool(json.loads((directory/'effective_config.json').read_text()).get('estimated_localization',False)) if (directory/'effective_config.json').exists() else False
    estimated_points=np.asarray(result['path'],dtype=float)
    samples=np.asarray(run['samples'],dtype=float)
    points=samples if estimated else estimated_points
    clock_valid=bool(len(points) and result['simulation_seconds']>=0 and np.all(np.diff(points[:,0])>=0) and
                     len(samples) and np.all(np.diff(samples[:,0])>=0))
    contacts=run.get('contacts',[])
    audit=[]
    previous_end=-math.inf
    chain_valid=True
    for index,stage in enumerate(mission['steps']):
        expected=config['steps'][index]
        task=stage['task'];start=stage['started_s'];end=stage['ended_s']
        ordered=(stage['index']==index+1 and stage['step_id']==expected['id'] and
                 task['category']==expected['category'] and task['color']==expected['color'] and
                 start>=previous_end and end>=start)
        previous_end=end;chain_valid &= ordered
        choices=[obj for obj in truth if obj['category']==task['category'] and obj['color']==task['color']]
        if len(choices)>1:raise ValueError('Audit requires a uniquely labelled target; duplicate categories/colors are ambiguous')
        target=choices[0] if choices else None
        segment=points[(points[:,0]>=start)&(points[:,0]<=end)] if len(points) else np.empty((0,4))
        evidence=stage.get('evidence',{})
        final=evidence.get('position',segment[-1,1:4].tolist() if len(segment) else None)
        nearest=samples[np.argmin(abs(samples[:,0]-end))] if len(samples) else None
        physical_final=nearest[1:4] if nearest is not None else None
        audit_final=physical_final if estimated else final
        distance=surface_distance_xy(audit_final,target) if audit_final is not None and target is not None else None
        sample_time_error=abs(float(nearest[0])-end) if nearest is not None else None
        sample_position_error=float(np.linalg.norm(nearest[1:4]-final)) if nearest is not None and final is not None else None
        independent_position_valid=bool(sample_time_error is not None and sample_time_error<=.3 and sample_position_error is not None and sample_position_error<=.1)
        detections=[]
        for event in events:
            if not start<=event['sim_time']<=end:continue
            for detection in event.get('detections',[]):
                if target is not None and detection['category']==task['category'] and detection['color']==task['color']:
                    detections.append((event['sim_time'],surface_error(detection['surface_world'],target)))
        errors=[error for _,error in detections]
        median=float(np.median(errors)) if errors else None
        # Aggregated pair lifetime may include gaps; overlapping stage assignment is conservative.
        overlapping=[c for c in contacts if c.get('first_time',-math.inf)<=end and c.get('last_time',math.inf)>=start]
        verify=runtime['verification']
        freshness=bool(evidence.get('verified') and evidence.get('category')==task['category'] and
                       evidence.get('color')==task['color'] and evidence.get('observation_time_s',-math.inf)>=start and
                       0<=end-evidence.get('observation_time_s',-math.inf)<verify['freshness_s'] and
                       evidence.get('verified_at_s')==end and evidence.get('hold_elapsed_s',0)>=task['hold_seconds'])
        runtime_contract=bool(freshness and stage['reason']=='visual_identity_range_heading_and_hold_verified' and
            evidence.get('speed_m_s',math.inf)<task['max_speed_at_completion'] and
            evidence.get('heading_error_deg',math.inf)<verify['heading_tolerance_deg'] and
            task['surface_standoff_m']-verify['distance_near_margin_m']<=evidence.get('distance_m',math.inf)<=
            task['surface_standoff_m']+verify['distance_far_margin_m'])
        strict=bool(clock_valid and ordered and stage['status']=='SUCCEEDED' and runtime_contract and independent_position_valid and
                    not overlapping and distance is not None and
                    max(0,task['surface_standoff_m']-.25)<=distance<task['surface_standoff_m']+.5 and
                    median is not None and median<.2)
        audit.append({'index':index+1,'step_id':stage['step_id'],'target':target,
            'requested_target':{'category':task['category'],'color':task['color']},
            'target_present_in_offline_truth':target is not None,'runtime_status':stage['status'],
            'reason':stage['reason'],'started_s':start,'ended_s':end,'duration_s':stage['duration_s'],
            'ordered':bool(ordered),'fresh_stage_completion_evidence':freshness,
            'recorded_runtime_contract_verified':runtime_contract,
            'path_length_m':float(np.linalg.norm(np.diff(segment[:,1:4],axis=0),axis=1).sum()) if len(segment)>1 else 0.,
            'final_target_surface_distance_xy_m':distance,'estimated_completion_position':final,
            'independent_sim_completion_position':physical_final.tolist() if physical_final is not None else None,'target_surface_error_median_m':median,
            'independent_sim_sample_time_error_s':sample_time_error,'independent_sim_position_error_m':sample_position_error,
            'first_matching_detection_s':detections[0][0] if detections else None,
            'contact_pairs_conservative_overlap':len(overlapping),'contact_evidence':contact_evidence(overlapping),
            'offline_verified':strict,'llm_calls':stage['llm_calls']})
    complete=bool(len(audit)==len(config['steps']) and all(s['runtime_status']=='SUCCEEDED' for s in audit) and chain_valid)
    verification={'scene':scene,'policy':result['policy'],'runtime_status':result['status'],'reason':result['reason'],
        'estimated_localization':estimated,'trajectory_source':'simulator_truth_offline' if estimated else 'semantic_path_truth_baseline',
        'planned_steps':len(config['steps']),'completed_steps':mission['completed_steps'],
        'ordered_sequence_completed':complete,'recorded_clock_valid':clock_valid,
        'simulation_seconds':result['simulation_seconds'],
        'path_length_m':float(np.linalg.norm(np.diff(points[:,1:4],axis=0),axis=1).sum()) if len(points)>1 else 0.,
        'llm_calls':result['llm_calls'],'contact_pairs':len(contacts),'contact_evidence':contact_evidence(contacts),
        'max_contact_impulse_norm':max((c.get('max_impulse_norm',0) for c in contacts),default=0.),
        'offline_verified':bool(result['status']=='SUCCEEDED' and complete and clock_valid and not contacts and all(s['offline_verified'] for s in audit)),
        'stages':audit,'truth_used_offline_only':True,
        'limitations':['Single run per configuration; no success-rate estimate.',
                      'Ideal range, estimated robot/camera pose; independent physics trajectory offline; fixed world Z=1 m.' if estimated else 'Ideal range and true robot/camera pose; fixed world Z=1 m.',
                      'Same projected-footprint distance and 3-D surface-error criteria as single-target audit.',
                      'Per-stage contacts use conservative overlap of aggregated pair lifetimes, not exact contact intervals.',
                      'Objects with the same category/color are not disambiguated; no arbitrary instance relations.']}
    output.mkdir(parents=True,exist_ok=False)
    (output/'audit.json').write_text(json.dumps(verification,ensure_ascii=False,indent=2))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,(ax,timeline)=plt.subplots(1,2,figsize=(14,6),gridspec_kw={'width_ratios':[1.4,1]})
    grid=np.load(directory/'semantic/map.npz');origin=grid['origin'];res=float(grid['res'])
    for field,color in [('free','#d6ebed'),('occupied','#777777')]:
        cells=np.argwhere(grid[field]);xy=origin+(cells+.5)*res
        ax.scatter(xy[:,0],xy[:,1],s=3,c=color,marker='s')
    colors=plt.get_cmap('tab10')
    for index,stage in enumerate(audit):
        seg=points[(points[:,0]>=stage['started_s'])&(points[:,0]<=stage['ended_s'])]
        if len(seg):
            requested=stage['requested_target']
            ax.plot(seg[:,1],seg[:,2],color=colors(index),lw=2,label=f"{index+1}: {requested['color']} {requested['category']}")
            ax.scatter(seg[-1,1],seg[-1,2],color=colors(index),marker='x',s=60)
        target=stage['target']
        if target is not None:ax.scatter(*target['position'][:2],color=colors(index),marker='*',s=140,edgecolor='black')
        timeline.barh(index,stage['duration_s'],left=stage['started_s'],color=colors(index),alpha=.7)
        timeline.text(stage['started_s'],index,f" {stage['runtime_status']} / {stage['duration_s']:.1f}s",va='center',fontsize=8)
    if len(points):ax.scatter(*points[0,1:3],color='green',marker='o',s=50,label='Mission start')
    ax.set_aspect('equal');ax.set_xlabel('World X (m)');ax.set_ylabel('World Y (m)');ax.legend(fontsize=8)
    ax.set_title('One continuous simulation / '+result['status'])
    timeline.set_yticks(range(len(audit)));timeline.set_yticklabels([s['step_id'] for s in audit],fontsize=8)
    timeline.set_xlabel('Simulation time (s)');timeline.set_title('Verified ordered stages')
    for contact in contacts:timeline.axvspan(contact.get('first_time',0),contact.get('last_time',0),color='red',alpha=.2)
    fig.tight_layout();fig.savefig(output/'mission_trajectory.png',dpi=160);plt.close(fig)
    print(json.dumps(verification,ensure_ascii=False,indent=2))
    return verification


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:analyze(args.directory,args.output)
    except ValueError as exc:parser.exit(2,str(exc)+'\n')


if __name__=='__main__':main()
