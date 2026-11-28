"""Validate calibrated camera rays with independent measured endpoint lengths.

Input records contain two distorted image pixels, two measured ray ranges or
optical-Z depths, and independently measured separation. No checkerboard scale
or solvePnP result may be substituted for that independent measurement.
"""
import argparse,json,hashlib
from pathlib import Path
import cv2
import numpy as np


def validate(calibration,measurements,depth_type='ray_range'):
    if depth_type not in ('ray_range','optical_z'):raise ValueError('Invalid depth type')
    k=np.asarray(calibration['k'],float);d=np.asarray(calibration['d'],float)
    if calibration['model'] not in ('plumb_bob','rational_polynomial') or k.shape!=(3,3):raise ValueError('Unsupported calibration')
    if not np.isfinite(k).all() or min(k[0,0],k[1,1])<=0 or not np.allclose(k[2],[0,0,1]) or not np.isfinite(d).all() or d.size not in (4,5,8,12,14):raise ValueError('Invalid camera parameters')
    width,height=calibration['resolution'];results=[]
    for m in measurements:
        pixels=np.asarray(m['pixels'],float);ranges=np.asarray(m['depths_m'],float);length=float(m['known_length_m'])
        if pixels.shape!=(2,2) or ranges.shape!=(2,) or not np.isfinite(pixels).all() or not np.isfinite(ranges).all() or (ranges<=0).any() or not np.isfinite(length) or length<=0:raise ValueError('Invalid measurement')
        if (pixels<0).any() or (pixels[:,0]>=width).any() or (pixels[:,1]>=height).any():raise ValueError('Measurement pixels outside calibration resolution')
        xy=cv2.undistortPoints(pixels.reshape(-1,1,2),k,d).reshape(-1,2)
        rays=np.column_stack([xy,np.ones(2)])
        if depth_type=='ray_range':rays/=np.linalg.norm(rays,axis=1,keepdims=True)
        points=rays*ranges[:,None]
        measured=float(np.linalg.norm(points[1]-points[0]));error=measured-length
        results.append({'id':m['id'],'known_length_m':length,'recovered_length_m':measured,
                        'signed_error_m':error,'absolute_relative_error':abs(error)/length,
                        'mean_depth_m':float(ranges.mean())})
    if not results:raise ValueError('No independent length measurements')
    return {'depth_type':depth_type,'measurements':results,
            'mean_absolute_relative_error':float(np.mean([r['absolute_relative_error'] for r in results])),
            'max_absolute_relative_error':max(r['absolute_relative_error'] for r in results),
            'warning':'Accuracy is limited to these independent range/length observations and their capture conditions. Range sensor calibration is also required.'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--calibration',type=Path,required=True);p.add_argument('--measurements',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    cal=json.loads(a.calibration.read_text());cal=cal.get('calibration',cal)
    data=json.loads(a.measurements.read_text());report=validate(cal,data['measurements'],data.get('depth_type','ray_range'))
    report['source_sha256']={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [a.calibration,a.measurements]}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+'\n')
