"""Compare frozen optical restoration and recognition under fixed-pose lamps.

Reference images and instance masks are offline diagnostics only. A new colour
fit uses medium-lit blue/yellow frames; red and other lamp levels never fit it.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from calibrate_underwater_color import calibrate
from evaluate_vision_calibration import measure
from evaluate_underwater_vision import iou
from semantic_vision import load_vision, enhance
from semantic_detector import Detector
from semantic_color import ColorModel
from underwater_optics import restore, depth_support

CASES = ('blue_pipe', 'yellow_box', 'red_box')
LIGHTS = ('off', 'scene', 'low', 'medium', 'high')
METHODS = ('raw', 'known_restore', 'known_preview', 'old_fit_restore',
           'lit_fit_restore', 'lit_fit_preview', 'reference')


def evaluate(source, output, model):
    output.mkdir(parents=True, exist_ok=True)
    fit_path = output/'medium_fit_profile.json'
    fit_report = calibrate([source/c/'medium/paired.npz' for c in CASES[:2]],
                           [source/CASES[2]/'medium/paired.npz'],
                           fit_path, output/'medium_fit_report.json')
    profiles = {
        'known': load_vision('config/semantic/vision_profiles/calibrated_restore.json'),
        'old': load_vision('config/semantic/vision_profiles/oceansim_measured_20261118.json'),
        'lit': load_vision(fit_path),
    }
    detector = Detector(model, .45)
    colors = ColorModel('config/semantic/color_model.npz')
    rows, sources = [], {}
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 16)
    overview = Image.new('RGB', (640*4, 400*3), 'white')
    overview_draw = ImageDraw.Draw(overview)
    for ci, case in enumerate(CASES):
        folder = source/case
        meta = json.loads((folder/'metadata.json').read_text())
        with np.load(folder/'object_masks.npz', allow_pickle=False) as data:
            masks = {k: data[k] for k in data.files}
        for light in LIGHTS:
            path = folder/light/'paired.npz'
            with np.load(path, allow_pickle=False) as data:
                rgb, ref, z = data['rgb'], data['reference'], data['depth']
            for key in ('attenuation_rgb', 'backscatter_rgb', 'veiling_rgb'):
                if not np.allclose(profiles['known'][key], meta[key], atol=1e-6):
                    raise ValueError('Known coefficients differ from capture metadata')
            outputs = {'raw': rgb, 'reference': ref}
            confidences = {}
            for key, label in (('known', 'known'), ('old', 'old_fit'), ('lit', 'lit_fit')):
                restored, metadata, confidence = restore(rgb, z, profiles[key], return_confidence=True)
                outputs[label+'_restore'] = restored
                confidences[label] = confidence
                if key != 'old': outputs[label+'_preview'] = enhance(rgb, z, profiles[key])
            valid = np.isfinite(z) & (z > .08) & (z < 8)
            dest = output/case/light
            dest.mkdir(parents=True, exist_ok=True)
            canvas = Image.new('RGB', (640*4, 400*2), 'white')
            draw = ImageDraw.Draw(canvas)
            for mi, method in enumerate(METHODS):
                out = outputs[method]
                predicted = detector.predict(out)
                row = {'case': case, 'lighting': light, 'method': method,
                       'split': 'fit_colour_source' if case != 'red_box' else 'held_out_of_colour_fit',
                       'all_valid': measure(out, ref, valid), 'objects': [], 'detections': predicted}
                for obj in meta['objects']:
                    mask = masks[obj['id']] & valid
                    x1, y1, x2, y2 = obj['bbox']
                    matches = [d for d in predicted if d['category'] == obj['category']
                               and iou(d['bbox'], obj['bbox']) >= .5]
                    actual_color, _, score = colors.classify(out[y1:y2, x1:x2])
                    support = depth_support(z, profiles['lit']['restoration']) & mask
                    row['objects'].append({
                        'id': obj['id'], 'expected_category': obj['category'],
                        'expected_color': obj['color'], 'whole_target': measure(out, ref, mask),
                        'lit_fit_supported_target': measure(out, ref, support),
                        'lit_fit_depth_support_fraction': float(support.sum()/max(1, mask.sum())),
                        'known_restore_active_target_fraction': float((confidences['known'][mask] > 0).mean()),
                        'lit_fit_active_target_fraction': float((confidences['lit_fit'][mask] > 0).mean()),
                        'target_luma_0_255': float((out @ np.array([.2126,.7152,.0722]))[mask].mean()),
                        'target_clipped_fraction_ge250': float((out.max(axis=2)[mask] >= 250).mean()),
                        'matched_yolo_score': max((d['detector_score'] for d in matches), default=None),
                        'color_from_gt_box': actual_color, 'color_score': score})
                rows.append(row)
                Image.fromarray(out).save(dest/(method+'.png'))
                col, line = mi%4, mi//4
                canvas.paste(Image.fromarray(out), (640*col, 400*line+35))
                draw.text((640*col+8,400*line+8), case+' / '+light+' / '+method, fill='black', font=font)
                if light == 'medium' and method in ('raw','known_restore','known_preview','reference'):
                    column = ('raw','known_restore','known_preview','reference').index(method)
                    overview.paste(Image.fromarray(out), (640*column,400*ci+35))
                    overview_draw.text((640*column+8,400*ci+8), case+' / 2x450 / '+method,fill='black',font=font)
            canvas.save(dest/'comparison.png')
            sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        for name in ('metadata.json','object_masks.npz','render_settings.json'):
            p = folder/name; sources[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    overview.save(output/'medium_overview.png')
    columns = ['case','lighting','method','target','mae_0_255','hue_error_deg','delta_e76',
               'target_luma_0_255','matched_yolo_score','color_from_gt_box','lit_fit_depth_support_fraction']
    with (output/'target_metrics.csv').open('w',newline='') as f:
        writer = csv.DictWriter(f, fieldnames=columns); writer.writeheader()
        for row in rows:
            for obj in row['objects']:
                record = {k:row[k] for k in ('case','lighting','method')}
                record.update(target=obj['id'])
                record.update({k:obj['whole_target'][k] for k in ('mae_0_255','hue_error_deg','delta_e76')})
                record.update({k:obj[k] for k in columns[7:]}); writer.writerow(record)
    report = {'capture_frames':15, 'method_evaluations':len(rows), 'rows':rows,
              'fit_range_m':fit_report['fit_range_m'], 'fit_warnings':fit_report['quality_warnings'],
              'limitations':[
                  'Three historical terminal viewpoints, not a blind test or a detector benchmark.',
                  'Blue/yellow medium fit; red is held out of this fit but previously inspected.',
                  'Other lamp intensities test transfer at the same three viewpoints.',
                  'Reference is same-light same-frame LDR before OceanSim optical postprocess, not an air image.',
                  'Preview exposure is intentional; reference MAE must not be used alone to rank previews.',
                  'GT boxes/masks only diagnose colour and matching offline; runtime retains raw detector/colour.',
                  'No explicit lamp-path attenuation, volumetric scattering, or real-camera port refraction.']}
    (output/'metrics.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    for p in [Path(__file__), Path('scripts/underwater_optics.py'), Path('scripts/semantic_vision.py'),
              Path('scripts/calibrate_underwater_color.py'), Path('scripts/evaluate_vision_calibration.py'),
              Path('scripts/semantic_detector.py'), Path('scripts/semantic_color.py'),
              Path('config/semantic/vision.json'), Path('config/semantic/color_model.npz'),model,
              Path('config/semantic/vision_profiles/oceansim_measured_20261118.json'),
              Path('config/semantic/vision_profiles/calibrated_restore.json')]:
        sources[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    (output/'sources.json').write_text(json.dumps(sources,indent=2)+'\n')
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--source',type=Path,default=Path('logs/rov_lighting_20261118'))
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--model',type=Path,default=Path('logs/semantic_detector_lit/train/weights/best.onnx'))
    a = p.parse_args(); cv2.setNumThreads(1)
    result = evaluate(a.source,a.output,a.model)
    print(json.dumps({'frames':result['capture_frames'],'evaluations':result['method_evaluations'],
                      'fit_range_m':result['fit_range_m'],'output':str(a.output)},indent=2))
