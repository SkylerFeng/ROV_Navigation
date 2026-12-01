import copy
import hashlib
import html
import json
import re
import shutil
from collections import Counter
from pathlib import Path

import cv2
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from evaluate_buoy_adaptation import evaluate
from evaluate_buoy_detection import annotate, match, overlap

root = Path.cwd()
source = root/'logs/buoy_generalization_20261129'
out = root/'docs/validation/buoy_generalization_20261129'
out.mkdir(parents=True, exist_ok=False)

def dump(relative, value):
    path = out/relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False)+'\n')

def archive(src, relative):
    dst = out/relative
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

models = json.loads((source/'models.json').read_text())
thresholds = json.loads((source/'thresholds.json').read_text())
freeze = json.loads((source/'freeze.json').read_text())
for path, expected in freeze['weight_sha256'].items():
    assert sha(path) == expected, path
for name in ('models.json', 'thresholds.json', 'freeze.json', 'commons_search.json', 'commons_targeted.json'):
    archive(source/name, 'provenance/'+name)
for name in ('buoy_shape_library.py', 'capture_buoy_detection.py', 'evaluate_buoy_adaptation.py',
             'evaluate_buoy_detection.py', 'evaluate_buoy_photo_probe.py'):
    archive(root/'scripts'/name, 'source_snapshot/'+name)
for name in ('novel_capture.log', 'novel_evaluation.log', 'real_evaluation.log', 'qualitative_evaluation.log'):
    archive(source/name, 'provenance/'+name)
archive(source/'novel_capture/annotations.json', 'simulation/annotations.json')
archive(source/'novel_capture/scene_session.usda', 'simulation/scene_session.usda')
archive(source/'novel_capture/shape_overview.jpg', 'simulation/shape_overview.jpg')
archive(source/'novel_dataset/split_manifest.json', 'simulation/split_manifest.json')

sim_metrics, sim_predictions = [], []
for model in models:
    name = model['name']
    path = source/('novel_'+name)
    for filename in ('metrics.json', 'predictions.json', 'sources.json', 'thresholds.json'):
        archive(path/filename, 'simulation/evaluations/'+name+'/'+filename)
    m = json.loads((path/'metrics.json').read_text())[0]
    rows = json.loads((path/'predictions.json').read_text())
    assert evaluate(rows, m['threshold']) == m['metrics']
    assert evaluate(rows, .25) == m['fixed_025']
    sim_metrics.append(m)
    sim_predictions.extend(rows)
dump('simulation/metrics.json', sim_metrics)

annotation = json.loads((source/'novel_capture/annotations.json').read_text())
frames = annotation['frames']
assert len(frames) == 360
assert all(sum(o['category']=='buoy' for o in f['objects']) == (2 if f['buoys_present'] else 0) for f in frames)
pairs = {}
for frame in frames:
    key = frame['view'].rsplit('_lamp', 1)[0]
    pairs.setdefault(key, []).append(frame)
for rows in pairs.values():
    assert len(rows) == 4
    assert {f['lamp_intensity_usd'] for f in rows} == {0., 250., 1500., 10000.}
    assert len({tuple(f['camera_xyz']) for f in rows}) == 1
    assert len({json.dumps(f['objects'], sort_keys=True) for f in rows}) == 1

grouped = {}
for model in models:
    rows = [r for r in sim_predictions if r['model']==model['name']]
    grouped[model['name']] = {
        'by_light_fixed025': {str(light): evaluate([r for r in rows if r['lamp_intensity_usd']==light], .25)['buoy']
                              for light in (0,250,1500,10000)},
        'by_angle_fixed025': {angle:evaluate([r for r in rows if r['angle']==angle],.25)['buoy']
                             for angle in ('level','oblique','upward')},
    }
dump('simulation/grouped_metrics.json', grouped)

# All photo metadata and manual annotations retained; do not relabel qualitative photos as negative images.
photo_sources = json.loads((source/'real_photos/sources.json').read_text())
archive(source/'real_photos/sources.json', 'real/sources.json')
for record in photo_sources:
    archive(root/record['path'], 'real/images/'+record['id']+'.jpg')
for name in ('split_manifest.json','split_manifest_pre_inference.json','annotation_review.jpg'):
    archive(source/'real_dataset'/name, 'real/'+name)
for name in ('metrics.json','sources.json','thresholds.json','predictions.json'):
    archive(source/'real_evaluation'/name, 'real/original_evaluation/'+name)
for name in ('predictions.json','sources.json'):
    archive(source/'qualitative_evaluation'/name, 'real/qualitative/'+name)

real_frames = json.loads((source/'real_dataset/split_manifest.json').read_text())['frames']
frame_map = {f['view']: f for f in real_frames}
original_predictions = json.loads((source/'real_evaluation/predictions.json').read_text())
corrected_predictions = [{**r, **frame_map[r['view']]} for r in original_predictions]
real_metrics = []
body_predictions = copy.deepcopy(corrected_predictions)
body_map = {
    'photo00':[75,105,738,713], 'photo01':[373,967,560,1050],
    'photo05':[424,274,672,479], 'photo06':[477,154,706,460],
    'photo07':[174,130,592,950], 'photo08':[194,151,582,619],
}
for row in body_predictions:
    if row['view'] in body_map:
        row['objects'][0]['bbox'] = body_map[row['view']]
        row['annotation'] = 'Post-hoc body-only diagnostic; excludes long thin stem/antenna. Not preregistered.'
for model in models:
    rows = [r for r in corrected_predictions if r['model']==model['name']]
    body_rows = [r for r in body_predictions if r['model']==model['name']]
    original_rows = [r for r in original_predictions if r['model']==model['name']]
    result = {'model':model['name'], 'frames':len(rows), 'threshold':thresholds[model['name']],
              'complete_assembly':evaluate(rows,thresholds[model['name']]),
              'fixed_025':evaluate(rows,.25),
              'body_only_posthoc':evaluate(body_rows,thresholds[model['name']]),
              'body_only_posthoc_fixed_025':evaluate(body_rows,.25),
              'original_annotation_fixed_025':evaluate(original_rows,.25)}
    real_metrics.append(result)
dump('real/metrics.json', real_metrics)
dump('real/corrected_predictions.json', corrected_predictions)
dump('real/body_only_posthoc_predictions.json', body_predictions)
dump('real/body_only_posthoc_annotations.json', {'body_boxes':body_map,'policy':'Post-hoc annotation scope sensitivity; same predictions/thresholds, no retraining. Main metrics use complete assembly.'})

# Verify hashes against the prior training datasets, and the source scene.
old = json.loads((root/'logs/buoy_iteration_20261129/dataset_replay/split_manifest.json').read_text())
old_hashes = {r['sha256'] for r in old['frames']+old['replay']}
novel_hashes = [sha(source/'novel_capture/underwater'/(f['view']+'.png')) for f in frames]
assert not set(novel_hashes) & old_hashes
assert annotation['scene_sha256'] == annotation['scene_sha256_after'] == sha(root/annotation['scene'])
assert annotation['script_sha256']==sha(root/'scripts/capture_buoy_detection.py')
assert annotation['shape_library_sha256']==sha(root/'scripts/buoy_shape_library.py')
audit = {'frames':len(frames),'unique_image_hashes':len(set(novel_hashes)),
         'buoy_instances':sum(o['category']=='buoy' for f in frames for o in f['objects']),
         'per_shape':dict(Counter(o['id'] for f in frames for o in f['objects'] if o['category']=='buoy')),
         'paired_camera_poses':len(pairs),'lighting_levels':[0,250,1500,10000],
         'paired_pose_and_entity_annotations_equal':True,
         'source_scene_unchanged':True,'all_four_model_hashes_unchanged':True,
         'novel_images_not_identical_to_prior_dataset':True,
         'metrics_recomputed_from_archived_predictions':True,
         'real_positive_images':6,'real_negative_images':1,'qualitative_only_images':3,
         'real_underwater_camera_images':0,
         'real_annotation_caveat':'Photo07 full-resolution box corrected after inference; initial annotations retained. Body-only analysis is post-hoc.',
         'no_training_or_test_threshold_selection':True,
         'incomplete_run':'novel_evaluation exited with status 143 after three model summaries and wrote no JSON; excluded. Rerun one model per process, all four completed.'}
dump('integrity_audit.json', audit)

# Curated rows chosen by layout/view, not by model score. All same-threshold comparisons.
labels = {'project_yolo11n':'Project YOLO11n','adapted_yolo11n':'Adapted YOLO11n','world_pretrained':'Pretrained World','world_replay':'Adapted World + replay'}
def figure(rows, targets, output, fixed=.25, note=None):
    fig, axes = plt.subplots(len(targets),len(models)+1,figsize=(19,max(3.4,len(targets)*3.1)),squeeze=False)
    for index,view in enumerate(targets):
        row = next(r for r in rows if r['view']==view)
        rgb = cv2.cvtColor(cv2.imread(row['path']),cv2.COLOR_BGR2RGB)
        objects = row.get('objects',[])
        axes[index,0].imshow(annotate(rgb,objects,truth=True));axes[index,0].set_title(view+' / GT' if 'objects' in row else view+' / unlabelled',fontsize=8)
        for col,model in enumerate(models,1):
            record = next(r for r in rows if r['view']==view and r['model']==model['name'])
            threshold = fixed if fixed is not None else thresholds[model['name']]
            pred=[p for p in record['predictions'] if p['score']>=threshold]
            axes[index,col].imshow(annotate(rgb,pred));axes[index,col].set_title(labels[model['name']]+f' / {threshold:.2f}',fontsize=8)
    for ax in axes.flat:ax.axis('off')
    if note:fig.suptitle(note,fontsize=10)
    fig.tight_layout();fig.savefig(out/output,dpi=135);plt.close(fig)

views = [f'layout{i:03d}_targets_level_0_lamp1500' for i in range(3)]
figure(sim_predictions,views,'novel_comparison_fixed025.png',note='Unseen simulated buoy shapes; all models at confidence 0.25; IoU 0.50')
figure(corrected_predictions,['photo05','photo06','photo07','photo08'],'real_comparison_fixed025.png',note='Real photo probe / complete-assembly boxes / all confidence 0.25; credits: real/SOURCES.md')
qual = json.loads((source/'qualitative_evaluation/predictions.json').read_text())
figure(qual,['photo03','photo09','photo10'],'real_qualitative_fixed025.png',note='Qualitative only: lifebuoy, spar marker and crowded fishing floats; no TP/FP counts; credits: real/SOURCES.md')
figure(body_predictions,['photo01','photo05'],'real_body_scope_fixed025.png',note='POST-HOC body-only annotation sensitivity; same predictions and confidence 0.25; credits: real/SOURCES.md')

fig,axes=plt.subplots(1,2,figsize=(14,5))
shape_names=list(annotation['shape_descriptions'])
x=np.arange(len(shape_names));width=.19
for i,m in enumerate(sim_metrics):
    per=m['fixed_025']['buoy']['per_object']
    axes[0].bar(x+(i-1.5)*width,[per[n]['tp']/per[n]['gt']*100 for n in shape_names],width,label=labels[m['model']])
axes[0].set_xticks(x);axes[0].set_xticklabels(['cone','can','spar','torpedo','net ring','flag'],rotation=20)
axes[0].set_ylabel('Recall at IoU 0.50 (%)');axes[0].set_ylim(0,100);axes[0].set_title('Novel shapes, confidence 0.25 (72 instances/type)')
for model in models:
    vals=grouped[model['name']]['by_light_fixed025'];axes[1].plot([0,1,2,3],[vals[str(light)]['tp']/108*100 for light in (0,250,1500,10000)],marker='o',label=labels[model['name']])
axes[1].set_xticks([0,1,2,3]);axes[1].set_xticklabels(['0','250','1500','10000']);axes[1].set_xlabel('USD lamp intensity (not watts/lux)');axes[1].set_ylabel('Recall (%)');axes[1].set_ylim(0,100);axes[1].set_title('Same camera poses across lighting; 108 instances/level');axes[1].legend(fontsize=8)
fig.tight_layout();fig.savefig(out/'metrics_overview.png',dpi=150);plt.close(fig)

# Include only selected sim rows as raw examples; full 360 images remain in logs.
for view in views:
    for channel in ('underwater','reference'):
        archive(source/'novel_capture'/channel/(view+'.png'),'simulation/examples/'+view+'_'+channel+'.png')

# Credits are essential for originals and all derived photo figures.
plain=lambda value:html.unescape(re.sub('<[^>]*>','',value)).strip()
credits=['# 网上照片出处与许可','',
         '所有照片来自 Wikimedia Commons。保留原始下载缩略图，作者与授权元数据见 sources.json；未将其作为训练数据。',
         '检测框拼图为本项目生成的派生展示，按 CC BY-SA 4.0 提供，并保留每个原作品的署名和原始许可。原始照片仍遵循各自下列许可。',
         'HTTP 下载失败的 Charlie buoy (429) 未用于实验。photo03/photo09/photo10 仅定性展示，不计入有标注指标。','']
for row in photo_sources:
    m=row['metadata'];credits += [f"## {row['id']}: {row['title']}",'',
        '作者：'+plain(m.get('Artist',{}).get('value','unknown')),
        '许可：'+m.get('LicenseShortName',{}).get('value','unknown'),
        '许可地址：'+m.get('LicenseUrl',{}).get('value',''),
        '来源：'+row['source_page'],
        '下载图片：'+row['image_url'],
        'SHA256：'+row['sha256'],'']
(out/'real/SOURCES.md').write_text('\n'.join(credits))
archive(source/'fetch_photos.py','provenance/fetch_photos.py')
archive(source/'package_generalization.py','provenance/package_generalization.py')
print('PACKAGED',out)
print('AUDIT',json.dumps(audit))
print('REAL_METRICS',[(m['model'],m['fixed_025']['buoy']['tp'],m['fixed_025']['buoy']['fp'],m['body_only_posthoc_fixed_025']['buoy']['tp'],m['body_only_posthoc_fixed_025']['buoy']['fp']) for m in real_metrics])
