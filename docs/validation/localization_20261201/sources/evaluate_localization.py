"""Offline pose scoring; only this process opens truth. No Sim(3) scale fit."""
import argparse,json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation,Slerp
from localization_geometry import pose_matrix


def read(path):return [json.loads(x) for x in path.read_text().splitlines()]


def evaluate(capture,run,use_map=False):
    truth=read(capture/'truth.jsonl');observed=read(run/'odom.jsonl');info=read(run/'odom_info.jsonl')
    tt=np.array([x['t'] for x in truth]);pp=np.array([x['p'] for x in truth]);qq=np.array([x['q_wxyz'][1:]+x['q_wxyz'][:1] for x in truth])
    stamps=[round(v['t'],6) for v in observed]
    if len(set(stamps))!=len(stamps):return {'passed':False,'reason':'duplicate pose stamps: possible multiple publishers/domain contamination','samples':len(observed)}
    if any(b<=a for a,b in zip(stamps,stamps[1:])):return {'passed':False,'reason':'nonmonotonic pose stamps','samples':len(observed)}
    valid=[v for v in observed if max(v['covariance'][::7])<1 and tt[0]<=v['t']<=tt[-1]]
    if not valid:return {'passed':False,'reason':'no valid estimates','samples':len(observed)}
    ts=np.array([v['t'] for v in valid]);gtp=np.stack([np.interp(ts,tt,pp[:,i]) for i in range(3)],axis=1)
    gtr=Slerp(tt,Rotation.from_quat(qq))(ts).as_matrix()
    e=np.array([pose_matrix(v['p'],v['q_xyzw']) for v in valid])
    if use_map:
        rows=read(run/'map_odom.jsonl');mt=np.array([v['t'] for v in rows]);mp=np.array([pose_matrix(v['p'],v['q_xyzw']) for v in rows])
        indices=np.searchsorted(mt,ts,side='right')-1
        e=mp[np.maximum(indices,0)]@e
    # Gauge alignment at first valid sample only. Fixed metric scale.
    alignment=pose_matrix(gtp[0],Rotation.from_matrix(gtr[0]).as_quat())@np.linalg.inv(e[0])
    aligned=alignment[None]@e;errors=np.linalg.norm(aligned[:,:3,3]-gtp,axis=1)
    rot=Rotation.from_matrix(np.transpose(gtr,(0,2,1))@aligned[:,:3,:3]).magnitude()*180/np.pi
    gaps=np.diff(np.r_[tt[0],ts,tt[-1]])
    status={'valid':len(valid),'samples':len(observed),'capture_samples':len(truth),
            'valid_fraction':len(valid)/len(truth),'lost_frames':sum(v['lost'] for v in info),
            'ate_rmse_m':float(np.sqrt(np.mean(errors**2))),'ate_max_m':float(errors.max()),
            'rotation_rmse_deg':float(np.sqrt(np.mean(rot**2))),'max_gap_s':float(gaps.max()),
            'tracking_time_p95_s':float(np.percentile([v['time_estimation'] for v in info],95)),
            'truth_path_m':float(np.linalg.norm(np.diff(pp,axis=0),axis=1).sum()),
            'alignment':'first valid pose SE(3) only; no scale fitting',
            'limits':{'ate_rmse_m':.15,'ate_max_m':.3,'rotation_rmse_deg':5.,'valid_fraction':.95,'max_gap_s':.6}}
    status['passed']=bool(status['ate_rmse_m']<.15 and status['ate_max_m']<.3 and status['rotation_rmse_deg']<5 and status['valid_fraction']>.95 and status['max_gap_s']<.6)
    return status,{'t':ts,'gt':gtp,'estimate':aligned[:,:3,3],'error':errors}


def main():
    p=argparse.ArgumentParser();p.add_argument('capture',type=Path);p.add_argument('run',type=Path);p.add_argument('--map',action='store_true');a=p.parse_args()
    value=evaluate(a.capture,a.run,a.map)
    if isinstance(value,tuple):
        result,data=value;np.savez_compressed(a.run/'scored.npz',**data)
    else:result=value
    (a.run/('map_evaluation.json' if a.map else 'evaluation.json')).write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
