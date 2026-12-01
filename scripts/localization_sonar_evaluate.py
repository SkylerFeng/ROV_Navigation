"""Score diagnostic planar FLS constraints against independent simulator truth."""
import argparse,json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation,Slerp
from localization_geometry import pose_matrix,planar


def main():
    p=argparse.ArgumentParser();p.add_argument('capture',type=Path);p.add_argument('run',type=Path);a=p.parse_args()
    truth=[json.loads(x) for x in (a.capture/'truth.jsonl').read_text().splitlines()]
    rows=[json.loads(x) for x in (a.run/'sonar.jsonl').read_text().splitlines()]
    tt=np.array([x['t'] for x in truth]);pp=np.array([x['p'] for x in truth]);qq=np.array([x['q_wxyz'][1:]+x['q_wxyz'][:1] for x in truth]);rot=Slerp(tt,Rotation.from_quat(qq))
    def at(t):
        pos=[np.interp(t,tt,pp[:,i]) for i in range(3)];mount=np.eye(3);mount[:2,2]=[.32,0]
        return planar(pose_matrix(pos,rot(t).as_quat()))@mount
    errors=[];angles=[]
    for row in rows:
        if not row['accepted'] or not tt[0]<=row['previous_t']<=row['t']<=tt[-1]:continue
        true=np.linalg.inv(at(row['previous_t']))@at(row['t']);estimate=np.array(row['previous_from_current']);delta=np.linalg.inv(true)@estimate
        errors.append(np.linalg.norm(delta[:2,2]));angles.append(abs(np.arctan2(delta[1,0],delta[0,0]))*180/np.pi)
    result={'frames':len(rows),'accepted':len(errors),'accepted_fraction':len(errors)/max(1,len(rows)),
            'relative_translation_rmse_m':float(np.sqrt(np.mean(np.array(errors)**2))) if errors else None,
            'relative_yaw_rmse_deg':float(np.sqrt(np.mean(np.array(angles)**2))) if angles else None,
            'mode':'diagnostic only; VO initializes matching, correlated observations; not fused',
            'limits':'Relative accuracy does not establish global observability, drift or recovery.'}
    (a.run/'sonar_evaluation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
