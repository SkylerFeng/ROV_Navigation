import json,sys,time
from pathlib import Path
sys.path.insert(0,'scripts')
from semantic_config import load_task,load_runtime,load_providers,effective_provider
from semantic_credentials import load_credentials
from semantic_mission_instruction import resolve_mission_instruction
load_credentials('.env.semantic');provider=effective_provider('qwen',load_providers())
cases=[('two_targets','先到蓝色管子附近，再到红色方块附近，每个目标表面保持一米。','accepted'),('negation','不要黄色管子，先靠近蓝色管子，再靠近红色方块，都保持一米。','accepted'),('undefined_AB','先到A物体附近，再到B物体附近。','clarify'),('unordered','去蓝色管子和红色方块附近。','clarify'),('unsupported_depth','先到蓝色管子附近，再下潜两米找到红色方块。','unsupported'),('missing_color','先去管子附近，再去红色箱子附近。','clarify'),('unsafe_distance','先靠近蓝色管子到十厘米，再去红色方块。','unsupported')]
rows=[];out=Path('logs/semantic_mission_20261129/instruction_probes.json')
for name,text,expected in cases:
 try:
  result=resolve_mission_instruction(text,'qwen',provider,load_runtime()['llm'],load_task())
  row={'name':name,'expected_status':expected,'actual_status':result['resolution']['status'],'matches_expected':expected==result['resolution']['status'],'record':result}
 except Exception as exc:row={'name':name,'expected_status':expected,'error_type':type(exc).__name__,'matches_expected':False}
 rows.append(row);out.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n');print(name,row.get('actual_status',row.get('error_type')),row['matches_expected'],flush=True)
