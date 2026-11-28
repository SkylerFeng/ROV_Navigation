"""Empirical in-water checkerboard calibration. Does not estimate a refractive port model.
Keep housing, focus, resolution and water conditions fixed. Holdout reprojection
is a diagnostic, not independent metric-distance validation.
"""
import argparse,json,hashlib
from pathlib import Path
import cv2
import numpy as np

def fit_observations(corners,names,size,grid,model='plumb_bob',max_view_rms_px=1.5):
    """Fit intrinsics on train views only; diagnose on held-out views/corners.

    This is an empirical central model. It does not calibrate a refractive port.
    Held-out poses use only alternating corners; the remaining corners test the
    prediction without reusing those same image points for pose estimation.
    """
    if model not in ('plumb_bob','rational_polynomial'):raise ValueError('Unsupported model')
    if not np.isfinite(max_view_rms_px) or max_view_rms_px<=0:raise ValueError('Invalid RMS threshold')
    if len(corners)<12 or len(corners)!=len(names):raise ValueError('Need >=12 detected board views')
    if len(set(names))!=len(names):raise ValueError('Duplicate calibration view names')
    grid=np.asarray(grid,np.float32)
    corners=[np.asarray(p,np.float32).reshape(-1,1,2) for p in corners]
    if any(len(p)!=len(grid) or not np.isfinite(p).all() for p in corners):raise ValueError('Invalid corner observations')
    holdout=[i for i in range(len(corners)) if i%5==0]
    train=[i for i in range(len(corners)) if i not in holdout]
    flags=cv2.CALIB_RATIONAL_MODEL if model=='rational_polynomial' else 0
    def fit(indices):
        return cv2.calibrateCameraExtended([grid]*len(indices),[corners[i] for i in indices],size,None,None,flags=flags)
    fitted=fit(train)
    per_view=fitted[-1].ravel()
    med=float(np.median(per_view));mad=float(np.median(np.abs(per_view-med)))
    threshold=min(max_view_rms_px,max(.3,med+4*1.4826*mad))
    rejected=[i for i,error in zip(train,per_view) if error>threshold]
    accepted=[i for i in train if i not in rejected]
    # Never make an underdetermined fit look better by discarding most views.
    if len(accepted)<8 or len(rejected)>len(train)//4:
        raise ValueError('Too many inconsistent calibration views; inspect board geometry/corner detections')
    if rejected:fitted=fit(accepted)
    rms,k,d,rvecs,tvecs,std_intrinsics,_,per_view=fitted
    if not np.isfinite(k).all() or not np.isfinite(d).all() or min(k[0,0],k[1,1])<=0:
        raise ValueError('Unstable camera calibration')
    d=d.ravel()[:8 if model=='rational_polynomial' else 5]
    errors=[];all_uv=[];all_delta=[]
    pose_indices=np.arange(len(grid))%2==0
    for i in holdout:
        ok,r,t=cv2.solvePnP(grid[pose_indices],corners[i][pose_indices],k,d)
        if not ok:raise ValueError('Held-out pose estimation failed')
        projected,_=cv2.projectPoints(grid,r,t,k,d)
        delta=(projected-corners[i]).reshape(-1,2)
        test=~pose_indices
        errors.append({'file':names[i],
                       'rms_px':float(np.sqrt(np.mean(np.sum(delta**2,axis=1)))),
                       'independent_corner_rms_px':float(np.sqrt(np.mean(np.sum(delta[test]**2,axis=1)))),
                       'pose_corners':int(pose_indices.sum()),'test_corners':int(test.sum()),
                       'estimated_board_distance_m':float(np.linalg.norm(t))})
        all_uv.append(corners[i].reshape(-1,2)[test]);all_delta.append(delta[test])
    uv=np.concatenate(all_uv);delta=np.concatenate(all_delta);spatial=[]
    for y in range(3):
        for x in range(4):
            mask=(uv[:,0]>=x*size[0]/4)&(uv[:,0]<(x+1)*size[0]/4)&(uv[:,1]>=y*size[1]/3)&(uv[:,1]<(y+1)*size[1]/3)
            spatial.append({'cell_xy':[x,y],'corners':int(mask.sum()),
                            'rms_px':float(np.sqrt(np.mean(np.sum(delta[mask]**2,axis=1)))) if mask.any() else None})
    coverage=np.zeros((6,8),np.uint8)
    for i in accepted:
        points=corners[i].reshape(-1,2)
        u=np.clip((points[:,0]/size[0]*8).astype(int),0,7)
        v=np.clip((points[:,1]/size[1]*6).astype(int),0,5)
        coverage[v,u]=1
    normals=np.array([cv2.Rodrigues(r)[0][:,2] for r in rvecs])
    tilts=np.degrees(np.arccos(np.clip(np.abs(normals[:,2]),0,1)))
    ranges=np.array([np.linalg.norm(t) for t in tvecs])
    warnings=[]
    if coverage.mean()<.5:warnings.append('Limited image coverage: add views near image edges and corners')
    if np.ptp(ranges)<.15*max(np.mean(ranges),1e-6):warnings.append('Limited distance diversity: acquire nearer and farther boards')
    if float(tilts.max())<15:warnings.append('Limited tilt diversity: acquire oblique board views')
    if max(e['independent_corner_rms_px'] for e in errors)>max_view_rms_px:warnings.append('Held-out corner error exceeds configured threshold')
    if rms>max_view_rms_px:warnings.append('Training RMS exceeds configured threshold')
    if model=='rational_polynomial':warnings.append('Rational model may overfit: compare held-out errors with plumb_bob')
    return {'model':model,'resolution':list(size),'k':k.tolist(),'d':d.tolist(),
            'train_rms_px':float(rms),'train_images':[names[i] for i in accepted],
            'rejected_train_images':[names[i] for i in rejected],'holdout':errors,
            'train_view_rms_px':np.asarray(per_view).ravel().tolist(),
            'intrinsics_stddev':np.asarray(std_intrinsics).ravel().tolist(),
            'holdout_spatial_4x3':spatial,'image_coverage_fraction_8x6':float(coverage.mean()),
            'estimated_training_range_m':[float(ranges.min()),float(ranges.max())],
            'estimated_tilt_deg':[float(tilts.min()),float(tilts.max())],
            'quality_warnings':warnings,'metric_validation_complete':False,
            'warning':'Empirical central model, not explicit flat-port refraction. Holdout corner/pose checks are not independent metric-distance validation.'}


def calibrate(images,cols,rows,square_m,model='plumb_bob',max_view_rms_px=1.5):
    if type(cols) is not int or type(rows) is not int or cols<3 or rows<3 or not np.isfinite(square_m) or square_m<=0:raise ValueError('Invalid board')
    grid=np.zeros((cols*rows,3),np.float32);grid[:,:2]=np.mgrid[:cols,:rows].T.reshape(-1,2)*square_m
    corners=[];names=[];size=None
    for path in images:
        im=cv2.imread(str(path),cv2.IMREAD_GRAYSCALE)
        if im is None:raise ValueError('Unreadable image '+str(path))
        current=(im.shape[1],im.shape[0])
        if size and current!=size:raise ValueError('Mixed image resolutions')
        size=current
        found,points=cv2.findChessboardCornersSB(im,(cols,rows))
        if found:corners.append(points.astype(np.float32));names.append(str(path))
    if len(corners)<12:raise ValueError('Need >=12 detected board views; include different depths, tilts and image edges')
    result=fit_observations(corners,names,size,grid,model,max_view_rms_px)
    result.update(square_m=square_m,board_inner_corners=[cols,rows],
                  source_sha256={str(path):hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in images})
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('images',type=Path);p.add_argument('--cols',type=int,required=True);p.add_argument('--rows',type=int,required=True);p.add_argument('--square-m',type=float,required=True);p.add_argument('--model',choices=['plumb_bob','rational_polynomial'],default='plumb_bob');p.add_argument('--max-view-rms-px',type=float,default=1.5);p.add_argument('--vision-output',type=Path,help='Optional ready-to-use vision config patch');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    files=sorted(x for x in a.images.iterdir() if x.suffix.lower() in ('.png','.jpg','.jpeg'))
    result=calibrate(files,a.cols,a.rows,a.square_m,a.model,a.max_view_rms_px);a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n')

    if a.vision_output:
        a.vision_output.parent.mkdir(parents=True,exist_ok=True)
        a.vision_output.write_text(json.dumps({'calibration':result},indent=2)+'\n')
