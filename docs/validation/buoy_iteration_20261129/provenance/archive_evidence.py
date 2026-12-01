import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path

root = Path.cwd()
source = root/'logs/buoy_iteration_20261129'
output = root/'docs/validation/buoy_iteration_20261129'
output.mkdir(parents=True, exist_ok=False)

def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False)+'\n')

def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

evaluations = [
    'adapted_yolo_val', 'adapted_yolo_test', 'adapted_world_val', 'adapted_world_test',
    'transfer_dark_v1', 'baseline_v2_val', 'baseline_v2_test', 'v1_mixed_test',
    'world_v2_final_val', 'world_v2_test', 'world_v2_transfer',
    'replay_val', 'replay_test', 'replay_transfer', 'fresh_test', 'regression_verified',
    'no_water_eval',
]
for name in evaluations:
    for filename in ('metrics.json', 'sources.json', 'thresholds.json'):
        src = source/name/filename
        if src.exists():
            copy(src, output/'evaluations'/name/filename)
    for filename in ('comparison.png',):
        if name in ('fresh_test', 'transfer_dark_v1', 'replay_test'):
            copy(source/name/filename, output/'evaluations'/name/filename)
for filename in ('historical_regression.json', 'fresh_freeze.json', 'fresh_models.json',
                 'fresh_thresholds.json', 'regression_models.json', 'prompt_probe.json',
                 'prompt_probe.py', 'check_historical.py'):
    copy(source/filename, output/'provenance'/filename)

for name in ('yolo11', 'world', 'world_v2', 'world_replay'):
    for filename in ('adaptation.json', 'args.yaml', 'results.csv'):
        copy(source/name/filename, output/'training'/name/filename)

for name in ('randomized', 'mixed_light', 'fresh_holdout', 'no_water'):
    copy(source/name/'annotations.json', output/'captures'/name/'annotations.json')
for name in ('dataset', 'dataset_v2', 'dataset_replay', 'fresh_dataset'):
    copy(source/name/'split_manifest.json', output/'datasets'/name/'split_manifest.json')
    config = source/name/'dataset.yaml'
    if config.exists():
        copy(config, output/'datasets'/name/'dataset.yaml')
for filename in ('capture_buoy_detection.py', 'evaluate_buoy_detection.py',
                 'train_buoy_adaptation.py', 'evaluate_buoy_adaptation.py',
                 'evaluate_buoy_regression.py'):
    copy(root/'scripts'/filename, output/'source_snapshot'/filename)

freeze = json.loads((source/'fresh_freeze.json').read_text())
for path, expected in freeze['weight_sha256'].items():
    assert sha(root/path) == expected, path
manifest = json.loads((source/'dataset_replay/split_manifest.json').read_text())
old = manifest['frames']+manifest['replay']
fresh = json.loads((source/'fresh_holdout/annotations.json').read_text())
fresh_hashes = {sha(source/'fresh_holdout/underwater'/(f['view']+'.png')) for f in fresh['frames']}
by_split = {split: {row['sha256'] for row in old if row['split'] == split} for split in ('train','val','test')}
legacy_test_paths = sorted((root/'logs/semantic_dataset_lit/images/test').glob('*.png'))
legacy_test_hashes = {sha(path) for path in legacy_test_paths}
assert all(not by_split[a] & by_split[b] for a,b in (('train','val'),('train','test'),('val','test')))
assert not fresh_hashes & set.union(*by_split.values())
assert not legacy_test_hashes & (by_split['train']|by_split['val'])
scene = root/fresh['scene']
assert sha(scene) == fresh['scene_sha256'] == fresh['scene_sha256_after']
audit = {
    'fresh_unique_images': len(fresh_hashes),
    'fresh_frames': len(fresh['frames']),
    'fresh_buoy_instances': sum(o['category']=='buoy' for f in fresh['frames'] for o in f['objects']),
    'fresh_negative_frames': sum(not f['buoys_present'] for f in fresh['frames']),
    'fresh_lamp_frame_counts': dict(Counter(f['lamp_intensity_usd'] for f in fresh['frames'])),
    'training_dataset_counts': {s:sum(r['split']==s for r in old) for s in by_split},
    'legacy_test_images': len(legacy_test_paths),
    'all_train_val_test_hash_sets_disjoint': True,
    'fresh_disjoint_from_all_prior_dataset_images': True,
    'legacy_test_disjoint_from_training_and_validation': True,
    'frozen_weight_hashes_unchanged': True,
    'scene_hash_unchanged': True,
    'fresh_capture_script_matches_current': fresh['script_sha256'] == sha(root/'scripts/capture_buoy_detection.py'),
    'source_hash_policy': 'Original source hashes remain in sources/annotations; current snapshots do not replace earlier hashes.',
    'excluded_evaluation': 'world_v2_val was evaluated while training was active; use world_v2_final_val with the frozen final checkpoint.',
    'holdout_scope': 'New random seed and positions, same object designs/background/renderer. Historical test and earlier new test were used for development diagnosis; only fresh was generated after freeze.',
}
dump(output/'integrity_audit.json', audit)

summary = {}
for name in evaluations:
    summary[name] = json.loads((source/name/'metrics.json').read_text())
dump(output/'metrics_summary.json', summary)

# Source hashes of the exact recorded runs, without changing old files.
observed = {}
for name in evaluations:
    path = source/name/'sources.json'
    if path.exists():
        data = json.loads(path.read_text())
        observed[name] = {p:h for p,h in data.get('sha256',{}).items() if p.endswith('.py')}
dump(output/'provenance/executed_source_hashes.json', observed)

# Detail failure evidence on saved predictions; no new tuning or inference.
copy(source/'fresh_test/predictions.json', output/'evaluations/fresh_test/predictions.json')
copy(source/'regression_verified/predictions.json', output/'evaluations/regression_verified/predictions.json')
copy(source/'transfer_dark_v1/predictions.json', output/'evaluations/transfer_dark_v1/predictions.json')
copy(source/'archive_evidence.py', output/'provenance/archive_evidence.py')
print(json.dumps(audit,ensure_ascii=False,indent=2))
print('ARCHIVE',output)
