"""Whole-run live navigation output audit, fixed configured map origin (no fitting)."""
import argparse,json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation,Slerp


def main():
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);a=p.parse_args()
    truth=[json.loads(x) for x in (a.run/'sim/truth.jsonl').read_text().splitlines()]
    nav=[json.loads(x) for x in (a.run/'estimate/navigation_odom.jsonl').read_text().splitlines()]
    status=[json.loads(x) for x in (a.run/'estimate/status.jsonl').read_text().splitlines()]
    tt=np.array([v['t'] for v in truth]);pp=np.array([v['p'] for v in truth]);qr=Slerp(tt,Rotation.from_quat([v['q_wxyz'][1:]+v['q_wxyz'][:1] for v in truth]))
    nav=[v for v in nav if tt[0]<=v['t']<=tt[-1]];ts=np.array([v['t'] for v in nav]);gtp=np.stack([np.interp(ts,tt,pp[:,i]) for i in range(3)],axis=1)
    error=np.linalg.norm(np.array([v['p'] for v in nav])-gtp,axis=1);angles=(qr(ts).inv()*Rotation.from_quat([v['q_xyzw'] for v in nav])).magnitude()*180/np.pi
    states={}
    for v in status:states[v['state']]=states.get(v['state'],0)+1
    result={'samples':len(nav),'alignment':'none; configured launch position only','position_rmse_m':float(np.sqrt(np.mean(error**2))),
            'position_max_m':float(error.max()),'rotation_rmse_deg':float(np.sqrt(np.mean(angles**2))),
            'initialization_s':float(ts[0]-tt[0]),'max_gap_after_init_s':float(np.diff(np.r_[ts,tt[-1]]).max()),'status_counts':states}
    result['passed']=bool(result['position_rmse_m']<.15 and result['position_max_m']<.3 and result['rotation_rmse_deg']<5 and result['max_gap_after_init_s']<.6)
    (a.run/'navigation_localization_audit.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
