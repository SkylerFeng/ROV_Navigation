"""Offline paired-frame colour, frozen-YOLO and synthetic geometry diagnostics.

Labels/reference frames are evaluation-only. No calibration is estimated from
the held-out red frame. Synthetic geometry is not a real underwater calibration.
"""
import argparse,hashlib,json,time
from pathlib import Path
import cv2
import numpy as np
from semantic_vision import load_vision,enhance
from underwater_optics import restore,depth_support
from semantic_detector import Detector
from evaluate_underwater_vision import iou
from calibrate_underwater_camera import fit_observations
from validate_underwater_geometry import validate


def measure(rgb,ref,mask):
    if not mask.any():return {'pixels':0,'mae_0_255':None,'hue_error_deg':None,'chroma_l1':None,'delta_e76':None}
    f=rgb.astype(np.float32)/255;reference=ref.astype(np.float32)/255
    hsv=cv2.cvtColor(f,cv2.COLOR_RGB2HSV);refh=cv2.cvtColor(reference,cv2.COLOR_RGB2HSV)
    colorful=mask&(refh[:,:,1]>.15)&(ref.max(axis=2)>20)
    hue=np.abs(hsv[:,:,0]-refh[:,:,0]);hue=np.minimum(hue,360-hue)
    chroma=f/np.maximum(f.sum(axis=2,keepdims=True),1e-6)
    refc=reference/np.maximum(reference.sum(axis=2,keepdims=True),1e-6)
    lab=cv2.cvtColor(f,cv2.COLOR_RGB2LAB);reflab=cv2.cvtColor(reference,cv2.COLOR_RGB2LAB)
    return {'pixels':int(mask.sum()),'hue_eligible_pixels':int(colorful.sum()),
            'mae_0_255':float(np.abs(rgb.astype(float)-ref)[mask].mean()),
            'hue_error_deg':float(hue[colorful].mean()) if colorful.any() else None,
            'chroma_l1':float(np.abs(chroma-refc)[mask].sum(axis=1).mean()),
            'delta_e76':float(np.linalg.norm(lab-reflab,axis=2)[mask].mean())}


def paired(source,output,profile,model):
    import matplotlib;matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    detector=Detector(model,.45);cfg=load_vision(profile);rows=[];sources={}
    methods=['none','white_balance','range_preserve','known_restore','known_preview','fitted_restore','calibrated_restore','reference']
    titles=['Underwater raw','Old gray-world WB','Known-renderer restore + exposure',
            'Known-renderer bounded restore','Known-renderer restore + luma fusion',
            'Measured restore (no exposure)','Measured restore + luma fusion','Pre-optics rendered reference']
    for case in ('blue_pipe','yellow_box','red_box'):
        folder=source/case;dest=output/case;dest.mkdir(parents=True,exist_ok=True)
        with np.load(folder/'paired.npz') as data:rgb=data['rgb'];ref=data['reference'];z=data['depth']
        with np.load(folder/'object_masks.npz') as data:masks={k:data[k] for k in data.files}
        metadata=json.loads((folder/'metadata.json').read_text())
        known=load_vision(Path('config/semantic/vision_profiles/calibrated_restore.json'))
        for key in ('attenuation_rgb','backscatter_rgb','veiling_rgb'):
            if not np.allclose(known[key],metadata[key],atol=1e-6):raise ValueError('Known-renderer profile differs from capture parameters')
        valid=np.isfinite(z)&(z>.08)&(z<8)&(ref.max(axis=2)>12)
        supported=depth_support(z,cfg['restoration'])&valid
        fig,axes=plt.subplots(2,4,figsize=(20,7));case_rows=[]
        for method,title,ax in zip(methods,titles,axes.ravel()):
            started=time.perf_counter()
            if method=='reference':out=ref.copy()
            elif method=='fitted_restore':out=restore(rgb,z,cfg)[0]
            elif method=='known_restore':out=restore(rgb,z,known)[0]
            elif method=='known_preview':out=enhance(rgb,z,known)
            elif method=='range_preserve':out=enhance(rgb,z,{**load_vision(),'method':'range_preserve'})
            else:out=enhance(rgb,z,{**cfg,'method':method})
            elapsed=(time.perf_counter()-started)*1000
            predicted=detector.predict(out);used=set();tp=0
            for det in sorted(predicted,key=lambda d:d['detector_score'],reverse=True):
                candidates=[(iou(det['bbox'],o['bbox']),i) for i,o in enumerate(metadata['objects'])
                            if i not in used and o['category']==det['category']]
                overlap,index=max(candidates,default=(0,-1))
                if overlap>=.5:used.add(index);tp+=1
            row={'case':case,'split':'held_out_colour_fit' if case=='red_box' else 'colour_fit_source',
                 'method':method,'preprocessing_ms':elapsed,'all_valid':measure(out,ref,valid),
                 'calibrated_support':measure(out,ref,supported),
                 'processed_detector_ablation':{'tp':tp,'fp':len(predicted)-tp,'fn':len(metadata['objects'])-tp},
                 'objects':[{'id':o['id'],'expected_color':o['color'],
                             'all_valid':measure(out,ref,masks[o['id']]&valid),
                             'calibrated_support':measure(out,ref,masks[o['id']]&supported)} for o in metadata['objects']]}
            rows.append(row);case_rows.append(row)
            cv2.imwrite(str(dest/(method+'.png')),cv2.cvtColor(out,cv2.COLOR_RGB2BGR))
            ax.imshow(out);ax.set_title(title,fontsize=10);ax.axis('off')
        fig.suptitle(case+(' | held-out colour-fit frame' if case=='red_box' else ' | colour-fit source frame'))
        fig.tight_layout();fig.savefig(dest/'comparison.png',dpi=150);plt.close(fig)
        (dest/'metrics.json').write_text(json.dumps(case_rows,indent=2,allow_nan=False)+'\n')
        for p in folder.iterdir():
            if p.is_file():sources[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
    sources[str(profile)]=hashlib.sha256(profile.read_bytes()).hexdigest()
    for p in (Path('config/semantic/vision.json'),Path('config/semantic/vision_profiles/calibrated_restore.json'),
              Path('scripts/evaluate_vision_calibration.py'),Path('scripts/underwater_optics.py'),Path('scripts/semantic_vision.py')):
        sources[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
    sources[str(model)]=hashlib.sha256(model.read_bytes()).hexdigest()
    (output/'paired_metrics.json').write_text(json.dumps(rows,indent=2,allow_nan=False)+'\n')
    (output/'paired_sources.json').write_text(json.dumps({'source_sha256':sources,
        'reference':'Pre-OceanSim optical postprocess LDR reference; includes scene water surface, materials and lights; not an in-air photograph.',
        'detector_note':'All method detections are processed-input ablations, not the raw-input safe runtime profile.',
        'split_note':'Blue/yellow frames fit the water response; red is held out of that fit, but is a previously inspected historical frame, not a blind prospective test.',
        'color_note':'HSV/chromaticity are relative to renderer reference. DeltaE76 assumes encoded sRGB for a diagnostic only; no real-camera colourimetric calibration.'},indent=2)+'\n')
    return rows


def geometry(output):
    import matplotlib;matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    rng=np.random.default_rng(1811);k=np.array([[580.,0,320],[0,585,240],[0,0,1]])
    d=np.array([.23,-.045,.003,-.002,.008]);grid=np.zeros((54,3),np.float32)
    grid[:,:2]=np.mgrid[:9,:6].T.reshape(-1,2)*.025
    corners=[]
    for n in range(24):
        r=rng.uniform([-.6,-.6,-.25],[.6,.6,.25]);t=np.array([-.1+rng.uniform(-.12,.12),-.06+rng.uniform(-.09,.09),rng.uniform(.5,1.)])
        uv,_=cv2.projectPoints(grid,r,t,k,d);uv+=rng.normal(0,.06,uv.shape)
        if n==7:uv+=rng.normal(0,3,uv.shape)
        corners.append(uv)
    report=fit_observations(corners,[f'synthetic_{i:02}' for i in range(24)],(640,480),grid)
    measurements=[]
    for z in (.7,1.5,3.):
        for x in (-.32,0,.32):
            points=np.array([[x*z-.12,-.12*z,z],[x*z+.12,.16*z,z]],float)
            uv,_=cv2.projectPoints(points,np.zeros(3),np.zeros(3),k,d)
            measurements.append({'id':f'z{z}_x{x}','pixels':uv.reshape(-1,2).tolist(),
                                 'depths_m':np.linalg.norm(points,axis=1).tolist(),
                                 'known_length_m':float(np.linalg.norm(points[1]-points[0]))})
    correct=validate(report,measurements)
    uncalibrated={**report,'k':(k*np.array([[1.12,1,1],[1,1.12,1],[1,1,1]])).tolist(),'d':[0.]*5}
    baseline=validate(uncalibrated,measurements)
    report['evidence_type']='Synthetic projected board corners with known distortion, noise and one outlier; not actual underwater imagery'
    (output/'synthetic_camera_calibration.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    (output/'synthetic_length_validation.json').write_text(json.dumps({'measurements':measurements,
        'before':baseline,'after':correct,'note':'Synthetic independent endpoint lengths/ranges. No real camera, port or range sensor was calibrated.'},indent=2)+'\n')
    xs=np.linspace(30,610,25);ys=np.linspace(25,455,19)
    u,v=np.meshgrid(xs,ys);normalized=np.column_stack([(u.ravel()-320)/580,(v.ravel()-240)/585,np.ones(u.size)])
    distorted,_=cv2.projectPoints(normalized,np.zeros(3),np.zeros(3),k,d)
    corrected=cv2.undistortPoints(distorted,np.array(report['k']),np.array(report['d']),P=k).reshape(*u.shape,2)
    fig,axes=plt.subplots(1,2,figsize=(12,4.8))
    for ax,points,title in zip(axes,[distorted.reshape(*u.shape,2),corrected],['Synthetic lens distortion','Rectified using fitted calibration']):
        for line in points:ax.plot(line[:,0],line[:,1],color='#2276a5',lw=.65)
        for line in points.transpose(1,0,2):ax.plot(line[:,0],line[:,1],color='#2276a5',lw=.65)
        ax.set(xlim=(0,640),ylim=(480,0),title=title,xlabel='u (px)',ylabel='v (px)');ax.set_aspect('equal')
    fig.tight_layout();fig.savefig(output/'synthetic_geometry.png',dpi=150);plt.close(fig)
    return {'rejected_train_images':report['rejected_train_images'],
            'holdout_corner_rms_px':max(e['independent_corner_rms_px'] for e in report['holdout']),
            'synthetic_length_error_before':baseline['mean_absolute_relative_error'],
            'synthetic_length_error_after':correct['mean_absolute_relative_error']}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=Path('logs/vision_color_fix_20261116/static_pairs'))
    p.add_argument('--profile',type=Path,default=Path('config/semantic/vision_profiles/oceansim_measured_20261118.json'))
    p.add_argument('--model',type=Path,default=Path('logs/semantic_detector_lit/train/weights/best.onnx'));p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    cv2.setNumThreads(1);a.output.mkdir(parents=True,exist_ok=True)
    rows=paired(a.source,a.output,a.profile,a.model);summary=geometry(a.output)
    print(json.dumps({'geometry':summary,'paired':[{k:r[k] for k in ('case','method','calibrated_support','processed_detector_ablation')} for r in rows]},indent=2))
