"""Download ROS apt packages into ignored user-local prefix, no sudo/host mutation."""
import argparse,hashlib,json,subprocess
from pathlib import Path


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[1]/'logs/localization_deps');a=p.parse_args()
    packages=['ros-humble-rtabmap-odom','ros-humble-rtabmap-slam','ros-humble-rtabmap-sync','ros-humble-rtabmap-util','ros-humble-imu-filter-madgwick']
    result=subprocess.check_output(['apt-get','-s','install',*packages],text=True)
    names=set(packages+[v.split()[1] for v in result.splitlines() if v.startswith('Inst ')])
    debs=a.output.resolve()/'debs';debs.mkdir(parents=True,exist_ok=True)
    subprocess.run(['apt-get','download',*sorted(names)],cwd=debs,check=True)
    manifest={}
    for deb in sorted(debs.glob('*.deb')):
        subprocess.run(['dpkg-deb','-x',str(deb),str(debs.parent/'root')],check=True)
        manifest[deb.name]=hashlib.sha256(deb.read_bytes()).hexdigest()
    (debs.parent/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')

if __name__=='__main__':main()
