import hashlib,json,shutil
from pathlib import Path
root=Path.cwd();logs=root/'logs/semantic_mission_20261129';out=root/'docs/validation/semantic_mission_20261129'
out.mkdir(parents=True,exist_ok=False)
names=['rule_yellow_red_v1','qwen_yellow_red_yellow_v2','qwen_yellow_red_yellow_v5','qwen_yellow_pipe_box_pipe_v6','missing_middle_v7']
def copy(src,dst):
 dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
summary=[];provenance={}
for name in names:
 src=logs/name;dst=out/name
 for filename in ['summary.json','effective_config.json','manifest.json','mission_instruction.json']:
  p=src/filename
  if p.exists():copy(p,dst/filename)
 for dirname in ['config','source_snapshot']:
  shutil.copytree(src/dirname,dst/dirname)
 for filename in ['result.json','mission_result.json','mission_progress.json','agent_memory.json','map.npz','events.jsonl']:
  p=src/'semantic'/filename
  if p.exists():copy(p,dst/'semantic'/filename)
 copy(src/'sim/run.json',dst/'sim/run.json');copy(src/'sim/lighting.json',dst/'sim/lighting.json')
 for stage in sorted((src/'semantic/stages').iterdir()):
  for filename in ['result.json','agent_memory.json','latest_detection.jpg','map.npz']:
   p=stage/filename
   if p.exists():copy(p,dst/'semantic/stages'/stage.name/filename)
 audit=logs/(name+'_final_audit')
 for filename in ['audit.json','mission_trajectory.png']:copy(audit/filename,dst/filename)
 a=json.loads((audit/'audit.json').read_text());summary.append({'name':name,**{k:a[k] for k in ['policy','runtime_status','completed_steps','planned_steps','simulation_seconds','path_length_m','contact_pairs','contact_evidence','offline_verified','llm_calls']}})
 manifest=json.loads((src/'manifest.json').read_text());entries={}
 for p in (src/'source_snapshot').glob('*.py'):
  digest=hashlib.sha256(p.read_bytes()).hexdigest();expected=manifest['sha256'].get('scripts/'+p.name)
  assert expected is None or digest==expected,(name,p.name)
  entries[p.name]={'sha256':digest,'matches_run_manifest':digest==expected,'recorded_in_manifest':expected is not None}
 provenance[name]=entries
 events=[json.loads(l) for l in (src/'semantic/events.jsonl').read_text().splitlines()]
 lines=['# 连续任务实际时间线','','| 仿真秒 | 段 | 事件 | 动作或结果 |','| ---: | ---: | --- | --- |']
 for e in events:
  if e['event'] not in ['mission_stage_started','mission_stage_completed','decision','agent_tool_result','navigation_no_progress','mission_scan_sector_completed','result']:continue
  detail=e.get('action',{});detail=(detail.get('action','')+' '+detail.get('reason_code','')) if isinstance(detail,dict) else str(detail)
  if e['event']=='mission_stage_completed':detail=e['stage']['step_id']+' / '+e['stage']['status']+' / '+e['stage']['reason']
  elif e['event']=='mission_stage_started':detail=e['target']['color']+' '+e['target']['category']
  elif e['event']=='agent_tool_result':detail=e.get('status','')+' / '+e.get('reason','')
  elif e['event']=='result':detail=e['status']+' / '+e['reason']
  elif e['event']=='mission_scan_sector_completed':detail='remaining='+str(e['remaining_sectors'])
  lines.append(f"| {e['sim_time']:.3f} | {e.get('mission_step','')} | {e['event']} | {detail} |")
 (dst/'agent_trace.md').write_text('\n'.join(lines)+'\n')
 for filename in ['navigation.log','semantic.log']:
  p=src/filename
  if p.exists() and p.stat().st_size<2_000_000:copy(p,dst/filename)
(out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
(out/'source_verification.json').write_text(json.dumps(provenance,indent=2)+'\n')
for name in ['regression_v7.log','mission_tests_v1.log','instruction_probes.log','instruction_probes_v3.json','instruction_probes_v3.log','three_stage_instruction_probe.json','probe_instructions.py']:
 copy(logs/name,out/'checks'/name)
for p in root.joinpath('scripts').glob('*mission*.py'):copy(p,out/'final_source_snapshot'/p.name)
for name in ['semantic_config.py','semantic_navigation.py','run_semantic_trial.py','semantic_debug.py','semantic_debug_viewer.py','analyze_semantic_trial.py']:
 copy(root/'scripts'/name,out/'final_source_snapshot'/name)
copy(logs/'package_mission.py',out/'checks/package_mission.py')
print(json.dumps(summary,ensure_ascii=False,indent=2))
print('PACKAGED',len([p for p in out.rglob('*') if p.is_file()]),'files')
