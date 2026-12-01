"""Conservative SE(2) FLS scan matching; fixed-depth operation only.

Range/azimuth detections are projected XY with elevation uncertainty. No z,
roll or pitch correction. Reject weak overlap, collapsed geometry and jumps.
This is a prototype constraint, not a complete sonar-inertial SLAM system.
"""
import numpy as np
from scipy.spatial import cKDTree


def match_scan(source,target,guess,max_distance=.18,min_points=25):
    source=np.asarray(source,float);target=np.asarray(target,float)
    if min(len(source),len(target))<min_points:return None,{'accepted':False,'reason':'too_few_returns'}
    tree=cKDTree(target);t=np.array(guess,dtype=float,copy=True)
    for _ in range(25):
        moved=source@t[:2,:2].T+t[:2,2];d,j=tree.query(moved)
        good=d<max_distance
        if good.sum()<min_points:return None,{'accepted':False,'reason':'insufficient_overlap'}
        cut=np.quantile(d[good],.85);good&=d<=cut
        a=moved[good];b=target[j[good]];ac=a-a.mean(0);bc=b-b.mean(0)
        u,s,v=np.linalg.svd(ac.T@bc);r=v.T@u.T
        if np.linalg.det(r)<0:v[-1]*=-1;r=v.T@u.T
        correction=np.eye(3);correction[:2,:2]=r;correction[:2,2]=b.mean(0)-r@a.mean(0)
        t=correction@t
        if np.linalg.norm(correction[:2,2])<1e-5 and abs(np.arctan2(r[1,0],r[0,0]))<1e-5:break
    moved=source@t[:2,:2].T+t[:2,2];d,j=tree.query(moved);good=d<max_distance
    ratio=float(good.mean());rmse=float(np.sqrt(np.mean(d[good]**2))) if good.any() else 1e3
    cov=np.linalg.eigvalsh(np.cov(moved[good].T)) if good.sum()>3 else [0,0]
    delta=np.linalg.inv(guess)@t
    accepted=bool(ratio>.55 and rmse<.07 and cov[0]>.015 and np.linalg.norm(delta[:2,2])<.12 and abs(np.arctan2(delta[1,0],delta[0,0]))<.1)
    detail={'accepted':accepted,'reason':'accepted' if accepted else 'quality_or_geometry_gate',
            'overlap':ratio,'rmse_m':rmse,'geometry_min_eigenvalue':float(cov[0]),'returns':len(source)}
    return (t if accepted else None),detail
