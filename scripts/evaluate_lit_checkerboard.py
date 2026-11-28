"""Actual rendered-image corner calibration, with independent simulator checks.

Board poses/CameraInfo are evaluation truth only. They never initialize the
intrinsic fit. Length evaluation uses captured range pixels, not PnP depths.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from calibrate_underwater_camera import fit_observations
from validate_underwater_geometry import validate
from semantic_vision import load_vision, enhance
from underwater_optics import restore


def sample_range(depth, pixels):
    pixels = np.asarray(pixels, np.float32).reshape(1,-1,2)
    values = cv2.remap(depth.astype(np.float32), pixels[:,:,0], pixels[:,:,1],
                       cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=float('nan'))
    return values.ravel()


def evaluate(source, output):
    output.mkdir(parents=True, exist_ok=True)
    meta = json.loads((source/'metadata.json').read_text())
    cols, rows = meta['board_inner_corners']; square = meta['board_square_m']
    grid = np.zeros((cols*rows,3),np.float32)
    grid[:,:2] = np.mgrid[:cols,:rows].T.reshape(-1,2)*square
    centered = grid.copy(); centered[:,:2] -= np.array([(cols-1)*square/2,(rows-1)*square/2])
    known = {'model':'plumb_bob','resolution':meta['resolution'],'k':meta['known_k'],'d':meta['known_d']}
    k = np.array(meta['known_k'])
    cfg = load_vision('config/semantic/vision_profiles/calibrated_restore.json')
    poses = {p['id']:p for p in meta['poses']}
    methods = ('raw','clahe_gray','known_restore','known_preview','reference')
    observations, diagnostics, sources = {}, [], {}
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',16)
    overview = Image.new('RGB',(640*4,400*2),'white'); draw = ImageDraw.Draw(overview)
    for li, light in enumerate(('scene','medium')):
        for method in methods:
            detected, details = {}, []
            dest = output/light/method; dest.mkdir(parents=True, exist_ok=True)
            for view, pose in poses.items():
                path = source/light/(view+'.npz')
                with np.load(path,allow_pickle=False) as data:
                    rgb, ref, z = data['rgb'], data['reference'], data['depth']
                if method == 'reference': image = ref
                elif method == 'known_restore': image = restore(rgb,z,cfg)[0]
                elif method == 'known_preview': image = enhance(rgb,z,cfg)
                else: image = rgb
                gray = cv2.cvtColor(image,cv2.COLOR_RGB2GRAY)
                if method == 'clahe_gray': gray = cv2.createCLAHE(2.,(8,8)).apply(gray)
                ok, points = cv2.findChessboardCornersSB(gray,(cols,rows),cv2.CALIB_CB_NORMALIZE_IMAGE)
                detail = {'view':view,'found':bool(ok)}
                display = cv2.cvtColor(gray,cv2.COLOR_GRAY2RGB) if method == 'clahe_gray' else image.copy()
                if ok:
                    detected[view] = points.astype(np.float32)
                    cv2.drawChessboardCorners(display,(cols,rows),points,True)
                    # Known geometry is ONLY used here to check renderer observations.
                    rotation = np.array(pose['rotation_camera'])
                    camera_points = centered@rotation.T+np.array(pose['center_camera_m'])
                    projected = camera_points@k.T; projected = projected[:,:2]/projected[:,2:]
                    detected_grid = points.reshape(rows,cols,2)
                    candidates = [detected_grid,detected_grid[::-1],detected_grid[:,::-1],detected_grid[::-1,::-1]]
                    aligned = min(candidates,key=lambda p:float(np.mean((p.reshape(-1,2)-projected)**2))).reshape(-1,2)
                    delta = aligned-projected
                    ranges = sample_range(z,aligned)
                    truth_ranges = np.linalg.norm(camera_points,axis=1)
                    detail.update(known_projection_rms_px=float(np.sqrt(np.mean(np.sum(delta**2,axis=1)))),
                                  mean_pixel_offset_xy=delta.mean(axis=0).tolist(),
                                  captured_range_truth_mae_m=float(np.abs(ranges-truth_ranges).mean()))
                Image.fromarray(display).save(dest/(view+'.png'))
                if view == 'view_09' and method in ('raw','clahe_gray','known_preview','reference'):
                    column = ('raw','clahe_gray','known_preview','reference').index(method)
                    overview.paste(Image.fromarray(display),(640*column,400*li+35))
                    draw.text((640*column+8,400*li+8),light+' / '+method+' / found='+str(bool(ok)),fill='black',font=font)
                details.append(detail)
                sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
            observations[light,method] = detected
            diagnostic = {'light':light,'method':method,'found':len(detected),'total':len(poses),
                          'detection_details':details}
            if len(detected) >= 12:
                names = sorted(detected)
                try:
                    fit = fit_observations([detected[n] for n in names],names,tuple(meta['resolution']),grid)
                    fit['capture_evidence'] = meta['evidence_type']
                    fit['source_camera_is_ideal_pinhole'] = True
                    (dest/'calibration.json').write_text(json.dumps(fit,indent=2,allow_nan=False)+'\n')
                    diagnostic.update(fit_status='fitted',train_rms_px=fit['train_rms_px'],
                                      max_holdout_corner_rms_px=max(h['independent_corner_rms_px'] for h in fit['holdout']),
                                      focal_relative_error_xy=[(fit['k'][i][i]/k[i,i]-1) for i in (0,1)],
                                      image_coverage_fraction=fit['image_coverage_fraction_8x6'],
                                      quality_warnings=fit['quality_warnings'])
                    # Test only board views held out of the camera fit. A long row
                    # and a long column both use observed pixels + range annotator.
                    measurements = []
                    for held in fit['holdout']:
                        name = held['file']; pts = detected[name].reshape(rows,cols,2)
                        with np.load(source/light/(name+'.npz'),allow_pickle=False) as data: depth = data['depth']
                        for label, points2, length in [('row',pts[rows//2,[0,-1]],(cols-1)*square),
                                                       ('column',pts[[0,-1],cols//2],(rows-1)*square)]:
                            measurements.append({'id':name+'_'+label,'pixels':points2.tolist(),
                                                 'depths_m':sample_range(depth,points2).tolist(),'known_length_m':length})
                    metric = {'measurements':measurements,'fitted':validate(fit,measurements),
                              'known_camera_info':validate(known,measurements),
                              'note':'Held-out image corners and bilinearly sampled clean simulator ray ranges; independent of PnP depth, but not a real sensor/housing validation.'}
                    (dest/'length_validation.json').write_text(json.dumps(metric,indent=2,allow_nan=False)+'\n')
                    diagnostic['mean_length_absolute_relative_error'] = metric['fitted']['mean_absolute_relative_error']
                    diagnostic['known_k_mean_length_absolute_relative_error'] = metric['known_camera_info']['mean_absolute_relative_error']
                except ValueError as error:
                    diagnostic.update(fit_status='rejected',fit_error=str(error))
            else: diagnostic.update(fit_status='insufficient_views')
            diagnostics.append(diagnostic)
    # Fair illumination comparison: same detected poses and same holdout split.
    common_comparison = {}
    common = sorted(set(observations['scene','clahe_gray']) & set(observations['medium','clahe_gray']))
    common_comparison['views'] = common
    if len(common) >= 12:
        for light in ('scene','medium'):
            obs = observations[light,'clahe_gray']
            try:
                fit = fit_observations([obs[n] for n in common],common,tuple(meta['resolution']),grid)
                (output/(light+'_common_calibration.json')).write_text(json.dumps(fit,indent=2,allow_nan=False)+'\n')
                common_comparison[light] = {'train_rms_px':fit['train_rms_px'],
                    'max_holdout_corner_rms_px':max(h['independent_corner_rms_px'] for h in fit['holdout']),
                    'focal_relative_error_xy':[(fit['k'][i][i]/k[i,i]-1) for i in (0,1)]}
            except ValueError as error: common_comparison[light] = {'fit_error':str(error)}
    overview.save(output/'checkerboard_overview.png')
    report = {'captured_views_per_light':len(poses),'rows':diagnostics,
              'matched_view_clahe_comparison':common_comparison,'camera_truth':known,
              'limitations':meta['limitations']+[
                  'Image detection rate across 24 designed poses is not a general camera calibration success rate.',
                  'Methods with different found views have different training/holdout data; use common-view comparison for lighting accuracy.',
                  'Range-based lengths use clean simulator range at detected corners, not noisy real depth.',
                  'All five distortion terms are fitted to a zero-distortion renderer, so fitted distortion is numerical/detection error.',
                  'Do not replace exact simulator CameraInfo by noisy fitted intrinsics.']}
    (output/'metrics.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    shutil.copy2(source/'metadata.json',output/'capture_metadata.json')
    for light in ('scene','medium'): shutil.copy2(source/light/'lighting.json',output/(light+'_lighting.json'))
    for path in [Path(__file__),Path('scripts/calibrate_underwater_camera.py'),Path('scripts/validate_underwater_geometry.py'),
                 Path('scripts/underwater_optics.py'),Path('scripts/semantic_vision.py'),source/'metadata.json',
                 source/'calibration_session.usda',Path('scripts/capture_lit_checkerboard.py'),
                 Path('config/semantic/vision.json'),Path('config/semantic/vision_profiles/calibrated_restore.json')]:
        sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    (output/'sources.json').write_text(json.dumps(sources,indent=2)+'\n')
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--source',type=Path,default=Path('logs/lit_checkerboard_20261118'))
    p.add_argument('--output',type=Path,required=True); a = p.parse_args(); cv2.setNumThreads(1)
    r = evaluate(a.source,a.output)
    print(json.dumps({'rows':[{k:v for k,v in row.items() if k != 'detection_details'} for row in r['rows']],
                      'common':r['matched_view_clahe_comparison']},indent=2))
