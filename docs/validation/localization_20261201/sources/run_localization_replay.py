"""Isolated RTAB-Map replay with graceful SQLite saving and frozen config."""
import argparse,json,os,signal,subprocess,time,hashlib,shutil,fcntl
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def stop(proc):
    if proc.poll() is None:
        proc.send_signal(signal.SIGINT)
        try:proc.wait(timeout=12)
        except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()


def main():
    p=argparse.ArgumentParser();p.add_argument('capture',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--config',type=Path);p.add_argument('--enhance',action='store_true');p.add_argument('--no-imu',action='store_true');p.add_argument('--degrade',default='none');p.add_argument('--rate',type=float,default=1)
    p.add_argument('--database',type=Path);p.add_argument('--known-map-start',action='store_true');p.add_argument('--domain',type=int,default=162)
    a=p.parse_args();a.capture=a.capture.resolve();a.output=a.output.resolve();a.output.mkdir(parents=True,exist_ok=False)
    domain_lock=open('/tmp/rov_localization_domain_'+str(a.domain)+'.lock','w')
    fcntl.flock(domain_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    env=dict(os.environ,ROS_DOMAIN_ID=str(a.domain));processes=[];files=[]
    def launch(name,cmd):
        f=(a.output/(name+'.log')).open('w');files.append(f)
        v=subprocess.Popen(cmd,env=env,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,start_new_session=True);processes.append(v);return v
    cfg=a.config.resolve() if a.config else ROOT/'config/localization/depth_icp.json';shutil.copy2(cfg,a.output/'rtabmap.json')
    (a.output/'run.json').write_text(json.dumps({'capture':str(a.capture),'imu':not a.no_imu,'degrade':a.degrade,'rate':a.rate,'enhance':a.enhance,
        'database_input':str(a.database) if a.database else None,'config_sha256':hashlib.sha256(cfg.read_bytes()).hexdigest(),'known_map_start':a.known_map_start},indent=2))
    source_dir=a.output/'sources';source_dir.mkdir()
    manifest={}
    for source in sorted((ROOT/'scripts').glob('*localization*')):
        if source.is_file():
            shutil.copy2(source,source_dir/source.name);manifest[source.name]=hashlib.sha256(source.read_bytes()).hexdigest()
    (a.output/'sources_sha256.json').write_text(json.dumps(manifest,indent=2)+'\n')
    db=a.output/'map.db'
    if a.database:shutil.copy2(a.database,db)
    try:
        launch('record',['python3','scripts/localization_record.py',str(a.output)])
        launch('rtabmap',['ros2','launch','scripts/localization.launch.py','database:='+str(db),
                          'use_imu:='+str(not a.no_imu).lower(),'imu_topic:='+('/unused/imu' if a.no_imu else '/rov/imu'),
                          'mapping_memory:='+str(not bool(a.database)).lower(),'config:='+str(a.output/'rtabmap.json'),*(['map_initial_pose:=0 0 0 0 0 0'] if a.known_map_start else [])])
        launch('sonar',['python3','scripts/localization_sonar_node.py','--ros-args','-p','use_sim_time:=true'])
        time.sleep(3)
        replay=launch('replay',['python3','scripts/localization_replay.py',str(a.capture),'--rate',str(a.rate),
                                '--degrade',a.degrade,*(['--no-imu'] if a.no_imu else []),*(['--enhance'] if a.enhance else [])])
        replay.wait(timeout=400)
        if replay.returncode:raise RuntimeError('sensor replay failed')
    finally:
        for proc in reversed(processes):stop(proc)
        for f in files:f.close()
    (a.output/'complete.json').write_text(json.dumps({'replay_exit':replay.returncode,'child_exit_codes':[v.returncode for v in processes]},indent=2)+'\n')

if __name__=='__main__':main()
