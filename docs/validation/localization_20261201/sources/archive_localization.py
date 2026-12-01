"""Archive compact evidence; exclude bulky sensor streams/SQLite, retain hashes."""
import argparse,gzip,hashlib,json,shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('raw',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True);manifest={};runs={}
    def copy(source,destination):
        destination.parent.mkdir(parents=True,exist_ok=True)
        if source.suffix in ('.jsonl','.log'):
            destination=destination.with_suffix(destination.suffix+'.gz')
            with source.open('rb') as src,destination.open('wb') as raw,gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0) as out:shutil.copyfileobj(src,out)
        else:shutil.copy2(source,destination)
        manifest[str(destination.relative_to(a.output))]=hashlib.sha256(destination.read_bytes()).hexdigest()
    names=['rgbdi01','enhance_icp01','enhance_visual02','roi_flow03','noimu04','map_localization05','sweep_rgbdi06','sweep_clean07','map_clean08','reverse09','gauge10','blackout11','noisy12','yaw_f2m13','yaw_icp14','yaw_depth15','map_known16','yaw_icp_backend17','depth_forward18','depth_forward19','depth_sweep20','depth_reverse21','point_forward22','point_yaw23','noguess_forward24','complexity25','hybrid_forward26','hybrid_yaw27','complexity_yaw28','complexity_sweep29','complexity_reverse30','depth_noise31','depth_map32','box_replay33','final_noise34','depth_blackout35','final_box36','closedloop01','closedloop02','closedloop03','closedloop_depth04','closedloop_box05','closedloop_box06','final_pipe07','final_box08','final_box09']
    keep={'odom.jsonl','odom_info.jsonl','map_odom.jsonl','sonar.jsonl','status.jsonl','navigation_odom.jsonl','events.jsonl','truth.jsonl','rtabmap.log','localization.log','simulation.log','replay.log','record.log','run.json','summary.json','result.json','effective_config.json','manifest.json','evaluation.json','map_evaluation.json','sonar_evaluation.json','complete.json','runtime_localization_audit.json','navigation_localization_audit.json','rtabmap.json','sources_sha256.json','scored.npz','trajectory.png','audit.json','localization_sensors.json','camera_calibration.json'}
    for name in names:
        source=a.raw/name
        if not source.exists():continue
        for f in source.rglob('*'):
            if not f.is_file():continue
            rel=f.relative_to(source)
            if 'sources' in rel.parts or 'diagnostics' in rel.parts or 'sensors' in rel.parts:continue
            if f.name in keep or (rel.parts[0]=='config' and f.suffix=='.json'):
                copy(f,a.output/'runs'/name/rel)
        runs[name]={'raw_local_directory':str(source.resolve()),'evaluation':json.loads((source/'evaluation.json').read_text()) if (source/'evaluation.json').exists() else None}
    # Preserve complete capture inventory hashes, sampled rendered sensor evidence and truth.
    inventory={}
    for name in ['probe01','probe02','probe03','sweep01','reverse01']:
        capture=a.raw/name
        if not capture.exists():continue
        inventory[name]={str(f.relative_to(capture)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(capture.rglob('*')) if f.is_file()}
        for filename in ['run.json','truth.jsonl','localization_sensors.json','camera_calibration.json']:
            if (capture/filename).exists():copy(capture/filename,a.output/'captures'/name/filename)
    (a.output/'capture_inventory.json').write_text(json.dumps(inventory,indent=2)+'\n')
    for f in [a.raw/'images.jpg',a.raw/'yaw_images.jpg',a.raw/'integration_test04.log',a.raw/'final_checks.log',ROOT/'logs/localization_deps/manifest.json']:
        if f.exists():copy(f,a.output/('dependencies.json' if f.name=='manifest.json' else f.name))
    current=a.output/'sources';current.mkdir(exist_ok=True)
    for f in sorted((ROOT/'scripts').glob('*localization*')):
        if f.is_file():copy(f,current/f.name)
    for name in ['run_sim.py','semantic_sensors.py','run_semantic_trial.py','analyze_semantic_trial.py','test_semantic_audit.py']:
        copy(ROOT/'scripts'/name,current/name)
    for f in (ROOT/'config/localization').glob('*.json'):copy(f,a.output/'config'/f.name)
    (a.output/'runs_index.json').write_text(json.dumps(runs,indent=2)+'\n')
    (a.output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('Archived',len(manifest),'files')

if __name__=='__main__':main()
