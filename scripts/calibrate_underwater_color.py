"""Fit separate attenuation/backscatter from aligned reference RGB-range pairs.

This calibration tool requires measured references with matching exposure and
illumination. It is not blind colour constancy or full Sea-thru estimation.
References and held-out labels are never consumed by the navigation process.
"""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from underwater_optics import to_domain


def fit_color(observed,reference,ranges,domain='renderer_ldr',max_samples=15000):
    observed=np.asarray(observed);reference=np.asarray(reference);ranges=np.asarray(ranges,float)
    if observed.dtype!=np.uint8 or reference.dtype!=np.uint8 or observed.shape!=reference.shape or observed.shape!=(*ranges.shape,3):
        raise ValueError('Expected aligned uint8 RGB reference/observation and ray range')
    valid=np.isfinite(ranges)&(ranges>.08)&(ranges<30)&(reference.max(axis=-1)<245)&(reference.max(axis=-1)>12)&(observed.max(axis=-1)<245)
    z=ranges[valid];j=to_domain(reference,domain)[valid];i=to_domain(observed,domain)[valid]
    if len(z)<300 or np.ptp(z)<.5:raise ValueError('Need >=300 valid colour samples spanning >=0.5 m')
    # No semantic labels or water coefficients enter fitting. Uniform deterministic
    # subsampling prevents large frames from exhausting the nonlinear solver.
    if len(z)>max_samples:
        indices=np.random.default_rng(1806).choice(len(z),max_samples,replace=False)
        z,j,i=z[indices],j[indices],i[indices]
    channels=[]
    for c in range(3):
        if np.ptp(j[:,c])<.05:raise ValueError('Insufficient reference intensity diversity in colour channel '+str(c))
        def residual(p):
            attenuation,scatter_rate,veil=p
            return j[:,c]*np.exp(-attenuation*z)+veil*(-np.expm1(-scatter_rate*z))-i[:,c]
        fits=[least_squares(residual,start,bounds=([0,0,0],[2,2,1]),loss='soft_l1',
                            f_scale=.008,max_nfev=250)
              for start in ([.05,.1,.15],[.2,.4,.4],[.5,.8,.7])]
        best=min(fits,key=lambda r:float(np.mean(residual(r.x)**2)))
        if not best.success:raise ValueError('Colour parameter fit did not converge')
        attenuation,scatter_rate,veil=best.x
        insignificant=veil*(-np.expm1(-scatter_rate*z.max()))<2/255
        # Tiny backscatter cannot identify its exponential rate reliably. State
        # that ambiguity and use zero contribution rather than inventing water.
        if insignificant:
            direct=least_squares(lambda p:j[:,c]*np.exp(-p[0]*z)-i[:,c],[attenuation],
                                 bounds=(0,2),loss='soft_l1',f_scale=.008)
            attenuation=float(direct.x[0]);scatter_rate=0.;veil=0.
        prediction=j[:,c]*np.exp(-attenuation*z)+veil*(-np.expm1(-scatter_rate*z))
        condition=float(np.linalg.cond(best.jac))
        at_bound=bool(np.any(best.x>[1.999,1.999,.999]))
        identified=not insignificant and condition<1000 and not at_bound
        channels.append({'channel':'RGB'[c],'attenuation_m_inv':float(attenuation),
                         'backscatter_m_inv':float(scatter_rate),'veiling':float(veil),
                         'backscatter_identifiable':bool(identified),
                         'fit_at_upper_bound':at_bound,
                         'jacobian_condition':condition if np.isfinite(condition) else None,
                         'fit_mae_domain':float(np.abs(prediction-i[:,c]).mean())})
    patch={'method':'calibrated_restore','detector_source':'raw','color_source':'raw',
           'attenuation_rgb':[r['attenuation_m_inv'] for r in channels],
           'backscatter_rgb':[r['backscatter_m_inv'] for r in channels],
           'veiling_rgb':[r['veiling'] for r in channels],
           'restoration':{'domain':domain,'range_m':[float(z.min()),float(z.max())]}}
    warnings=['Channel '+r['channel']+': backscatter magnitude/rate are not separately identified; use only as an effective correction within the measured range'
              for r in channels if not r['backscatter_identifiable']]
    return patch,{'sample_count':len(z),'channels':channels,'fit_range_m':[float(z.min()),float(z.max())],
                  'quality_warnings':warnings,'physical_parameter_identification_complete':not bool(warnings),
                  'warning':'Paired-reference, constant-coefficient fit. Not full Sea-thru, not a sensor spectral calibration, and not valid outside measured illumination/range without validation.'}


def read_pairs(paths):
    observations=[];references=[];ranges=[]
    for path in paths:
        with np.load(path,allow_pickle=False) as f:
            rgb=f['rgb'];ref=f['reference'];z=f['depth']
            if rgb.shape!=ref.shape or rgb.shape!=(*z.shape,3) or rgb.dtype!=np.uint8 or ref.dtype!=np.uint8:raise ValueError('Invalid RGB-D pair '+str(path))
            observations.append(rgb.reshape(-1,3));references.append(ref.reshape(-1,3));ranges.append(z.ravel())
    if not paths:raise ValueError('At least one reference pair required')
    return np.concatenate(observations),np.concatenate(references),np.concatenate(ranges)


def calibrate(train,holdout,output,report_path,domain='renderer_ldr'):
    train=[p.resolve() for p in train];holdout=[p.resolve() for p in holdout]
    if len(set(train))!=len(train) or len(set(holdout))!=len(holdout) or set(train)&set(holdout):
        raise ValueError('Train/holdout sources must be distinct')
    # Hash identity also catches copies of the same capture under another name.
    hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in train+holdout}
    if set(hashes[str(p)] for p in train)&set(hashes[str(p)] for p in holdout):raise ValueError('Duplicate capture across train and holdout')
    patch,report=fit_color(*read_pairs(train),domain=domain)
    if holdout:
        from semantic_vision import load_vision
        from semantic_config import merge_known
        from underwater_optics import restore,depth_support
        cfg=merge_known(load_vision(),patch,'vision');validation=[]
        for path in holdout:
            with np.load(path,allow_pickle=False) as f:
                rgb=f['rgb'];ref=f['reference'];z=f['depth']
            recovered,metadata=restore(rgb,z,cfg);mask=depth_support(z,cfg['restoration'])
            mask &= (ref.max(axis=-1)>12)&(ref.max(axis=-1)<245)
            if not mask.any():raise ValueError('No held-out pixels inside fitted range')
            validation.append({'file':str(path),'pixels':int(mask.sum()),
                               'raw_mae_0_255':float(np.abs(rgb.astype(float)-ref)[mask].mean()),
                               'restored_mae_0_255':float(np.abs(recovered.astype(float)-ref)[mask].mean()),**metadata})
        report['holdout']=validation
    report['domain']=domain;report['source_sha256']=hashes
    report['train_sources']=[str(p) for p in train];report['holdout_sources']=[str(p) for p in holdout]
    report['profile']=patch
    output.parent.mkdir(parents=True,exist_ok=True);report_path.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(patch,indent=2)+'\n');report_path.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--train',nargs='+',type=Path,required=True);p.add_argument('--holdout',nargs='+',type=Path,required=True)
    p.add_argument('--domain',choices=['renderer_ldr','srgb_linear'],default='renderer_ldr');p.add_argument('--output',type=Path,required=True);p.add_argument('--report',type=Path,required=True);a=p.parse_args()
    report=calibrate(a.train,a.holdout,a.output,a.report,a.domain)
    print(json.dumps({'profile':str(a.output),'holdout':report.get('holdout',[])},indent=2))
