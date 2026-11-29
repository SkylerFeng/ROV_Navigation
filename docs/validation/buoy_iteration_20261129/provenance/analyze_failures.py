import json
from collections import Counter
from pathlib import Path
from evaluate_buoy_detection import match, overlap
from evaluate_buoy_adaptation import evaluate

r=Path('logs/buoy_iteration_20261129')
out=Path('docs/validation/buoy_iteration_20261129')
fresh=json.loads((r/'fresh_test/predictions.json').read_text())
models=json.loads((r/'fresh_thresholds.json').read_text())
groups={}
for model,threshold in models.items():
 rows=[x for x in fresh if x['model']==model]
 groups[model]={str(lamp):evaluate([x for x in rows if x['lamp_intensity_usd']==lamp],threshold)['buoy'] for lamp in sorted({x['lamp_intensity_usd'] for x in rows})}
(out/'fresh_by_illumination.json').write_text(json.dumps(groups,indent=2)+'\n')
legacy=json.loads((r/'regression_verified/predictions.json').read_text())
original={x['path']:x for x in legacy if x['model']=='project_yolo11n'}
candidate=[x for x in legacy if x['model']=='world_replay']
failures=[]
for row in candidate:
 preds=[x for x in row['predictions'] if x['score']>=.6]
 pairs=match(preds,row['objects'])
 old=original[row['path']]
 oldpairs=match([x for x in old['predictions'] if x['score']>=.6],old['objects'])
 for obj in row['objects']:
  if not any(o is obj for _,o in pairs):
   best=max((x for x in row['predictions'] if x['category']==obj['category']),key=lambda x:overlap(x['bbox'],obj['bbox']),default=None)
   failures.append({'path':row['path'],'object':obj,'original_detected_at_06':any(o['id']==obj['id'] for _,o in oldpairs),'candidate_best':best,'candidate_best_iou':overlap(best['bbox'],obj['bbox']) if best else 0})
(out/'legacy_failure_cases.json').write_text(json.dumps(failures,indent=2)+'\n')
print('NEW_LEGACY_MISSES',json.dumps([x for x in failures if x['original_detected_at_06']],indent=2))
print('FRESH_LIGHTS', {m:{l:(v['tp'],v['fp'],v['fn']) for l,v in groups[m].items()} for m in groups})
# A compact three-row visual: illumination transfer, semantic confusion, remaining old-class regression.
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import cv2
from evaluate_buoy_detection import annotate
dark=json.loads((r/'transfer_dark_v1/predictions.json').read_text())
dark=next(x for x in dark if x['model']=='adapted_world' and x['view']=='targets_level_2m')
new=next(x for x in fresh if x['model']=='world_pretrained' and x['view']=='layout005_targets_upward_2')
miss=next(x for x in failures if x['original_detected_at_06'])
old_candidate=next(x for x in candidate if x['path']==miss['path'])
fig,axes=plt.subplots(3,3,figsize=(14,9))
examples=[(dark, [('bright-only World / 0.60',dark,.6),('replay World / 0.60',next(x for x in json.loads((r/'replay_transfer/predictions.json').read_text()) if x['view']==dark['view']),.6)]),
(new,[('pretrained World / 0.05',new,.05),('replay World / 0.60',next(x for x in fresh if x['model']=='world_replay' and x['view']==new['view']),.6)]),
(old_candidate,[('project YOLO11n / 0.60',original[miss['path']],.6),('replay World / 0.60',old_candidate,.6)])]
for i,(truth,comparisons) in enumerate(examples):
 rgb=cv2.cvtColor(cv2.imread(truth['path']),cv2.COLOR_BGR2RGB)
 axes[i,0].imshow(annotate(rgb,truth['objects'],truth=True));axes[i,0].set_title(Path(truth['path']).stem+' / GT',fontsize=8)
 for j,(label,record,threshold) in enumerate(comparisons,1):
  axes[i,j].imshow(annotate(rgb,[p for p in record['predictions'] if p['score']>=threshold]));axes[i,j].set_title(label,fontsize=9)
for ax in axes.flat:ax.axis('off')
fig.tight_layout();fig.savefig(out/'failure_cases.png',dpi=150);plt.close(fig)
