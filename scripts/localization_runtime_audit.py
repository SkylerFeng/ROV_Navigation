"""Audit live world-frame navigation poses against held-out physics samples."""
import argparse,json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation,Slerp


def main():
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);a=p.parse_args()
    truth=[json.loads(x) for x in (a.run/'sim/truth.jsonl').read_text().splitlines()]
    events=[json.loads(x) for x in (a.run/'semantic/events.jsonl').read_text().splitlines()]
    rows=[v for v in events if v['event']=='tracking' and 'position' in v and 'yaw' in v]
    tt=np.array([v['t'] for v in truth]);pp=np.array([v['p'] for v in truth]);rr=Slerp(tt,Rotation.from_quat([v['q_wxyz'][1:]+v['q_wxyz'][:1] for v in truth]))
    errors=[];yaws=[];ts=[]
    for v in rows:
        t=v.get('t',v['sim_time'])
        if not tt[0]<=t<=tt[-1]:continue
        target=[np.interp(t,tt,pp[:,i]) for i in range(3)];gt=rr(t).as_matrix();yaw=np.arctan2(gt[1,0],gt[0,0])
        errors.append(np.linalg.norm(np.array(v['position'])-target));yaws.append(abs(np.arctan2(np.sin(v['yaw']-yaw),np.cos(v['yaw']-yaw)))*180/np.pi);ts.append(t)
    result={'samples':len(errors),'alignment':'none; configured deployment pose only','position_rmse_m':float(np.sqrt(np.mean(np.array(errors)**2))),
            'position_max_m':float(max(errors)),'yaw_rmse_deg':float(np.sqrt(np.mean(np.array(yaws)**2))),
            'max_tracking_gap_s':float(np.diff(ts).max()) if len(ts)>1 else None,
            'limitation':'Tracker status only when a reference exists; not whole-run availability. Timing is status time, bounded estimator latency remains.'}
    result['passed']=bool(result['position_rmse_m']<.15 and result['position_max_m']<.3 and result['yaw_rmse_deg']<5)
    (a.run/'runtime_localization_audit.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
