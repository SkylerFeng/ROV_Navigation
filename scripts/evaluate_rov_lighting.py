"""Offline fixed-pose light ablation; instance masks never enter navigation."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from semantic_detector import Detector
from semantic_color import ColorModel
from evaluate_underwater_vision import iou


def evaluate(source, output, model):
    output.mkdir(parents=True,exist_ok=True)
    detector=Detector(model,.45)
    color=ColorModel('config/semantic/color_model.npz')
    font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',18)
    modes=('off','scene','low','medium','high')
    cases=('blue_pipe','yellow_box','red_box')
    rows=[];sources={}
    overview=Image.new('RGB',(1920,1200),'white')
    overview_draw=ImageDraw.Draw(overview)
    for case_index,case in enumerate(cases):
        folder=source/case;dest=output/case;dest.mkdir(exist_ok=True)
        meta=json.loads((folder/'metadata.json').read_text())
        with np.load(folder/'object_masks.npz',allow_pickle=False) as data:
            masks={key:data[key] for key in data.files}
        canvas=Image.new('RGB',(1280,2000),'white');draw=ImageDraw.Draw(canvas)
        for row_index,mode in enumerate(modes):
            capture=folder/mode
            with np.load(capture/'paired.npz',allow_pickle=False) as data:
                rgb=data['rgb'];reference=data['reference']
            predicted=detector.predict(rgb)
            objects=[]
            for obj in meta['objects']:
                mask=masks[obj['id']]
                lum=rgb@np.array([.2126,.7152,.0722])
                ref_lum=reference@np.array([.2126,.7152,.0722])
                x1,y1,x2,y2=obj['bbox']
                matching=[d for d in predicted if d['category']==obj['category'] and iou(d['bbox'],obj['bbox'])>=.5]
                objects.append({'id':obj['id'],'expected_category':obj['category'],
                                'expected_color':obj['color'],'pixels':int(mask.sum()),
                                'raw_luma_mean_0_255':float(lum[mask].mean()),
                                'reference_luma_mean_0_255':float(ref_lum[mask].mean()),
                                'raw_dark_fraction_max_channel_lt20':float((rgb.max(2)[mask]<20).mean()),
                                'raw_clipped_fraction_any_channel_ge250':float((rgb.max(2)[mask]>=250).mean()),
                                'color_from_gt_box':color.classify(rgb[y1:y2,x1:x2])[0],
                                'matched_yolo_score':max((d['detector_score'] for d in matching),default=None)})
            rows.append({'case':case,'lighting':mode,'objects':objects,'raw_detections':predicted})
            for column,name in enumerate(('underwater','preview')):
                image=Image.open(capture/(name+'.png')).convert('RGB')
                canvas.paste(image,(640*column,400*row_index+35))
                draw.text((640*column+10,400*row_index+7),case+' | '+mode+' | '+('raw camera' if name=='underwater' else 'processed preview'),fill='black',font=font)
            target=dest/mode;target.mkdir(exist_ok=True)
            for name in ('underwater.png','preview.png','reference.png','lighting.json'):
                shutil.copy2(capture/name,target/name)
        canvas.save(dest/'comparison.png')
        for column,(mode,name) in enumerate((('scene','underwater'),('medium','underwater'),('medium','preview'))):
            overview.paste(Image.open(folder/mode/(name+'.png')),(640*column,400*case_index+35))
            title=case+' | '+('original lamp / raw' if column==0 else '2 x 450 / '+name)
            overview_draw.text((640*column+10,400*case_index+7),title,fill='black',font=font)
        for name in ('metadata.json','render_settings.json'):
            shutil.copy2(folder/name,dest/name)
        for p in folder.rglob('*'):
            if p.is_file():sources[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
    overview.save(output/'lighting_overview.png')
    report={'frames':len(rows),'frozen_yolo_confidence':.45,'matching_iou':.5,'rows':rows,
            'limitations':['Three historic end-of-task viewpoints, not a detection benchmark or success-rate estimate.',
                           'Object masks and GT boxes are used offline for brightness/color diagnostics only.',
                           'RGB luma here is computed on encoded renderer LDR values, not physical luminance or lux.',
                           'Lamp intensity is normalized USD renderer intensity, not measured watts.',
                           'No explicit water attenuation along lamp-to-target path or illumination-dependent volumetric backscatter.',
                           'Exposure/tone mapper and ambient lights are unchanged between modes; recorded in render_settings.json.',
                           'High illumination makes the red-box detector miss; brightness alone is not recognition quality.']}
    (output/'metrics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    for p in [Path(__file__),Path('scripts/rov_lighting.py'),Path('config/lighting.json'),Path('config/semantic/vision.json'),Path('scripts/underwater_optics.py'),model,Path('config/semantic/color_model.npz')]:
        sources[str(p)]=hashlib.sha256(p.read_bytes()).hexdigest()
    (output/'sources.json').write_text(json.dumps(sources,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--model',type=Path,default=Path('logs/semantic_detector_lit/train/weights/best.onnx'))
    args=parser.parse_args()
    result=evaluate(args.source,args.output,args.model)
    print(json.dumps({'frames':result['frames'],'output':str(args.output)},indent=2))
