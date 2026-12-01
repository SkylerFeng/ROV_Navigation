import json,sys
from pathlib import Path
import cv2,torch
from ultralytics import YOLO,YOLOWorld
sys.path.insert(0,'scripts')
from evaluate_buoy_detection import match
from semantic_detector import Detector
torch.set_num_threads(2);cv2.setNumThreads(1)
root=Path('logs/buoy_iteration_20261129');dataset=Path('logs/semantic_dataset_lit');files=sorted((dataset/'images/test').glob('*.png'))
configs=[('project_yolo11n','onnx','artifacts/detectors/hardening_20261116/best.onnx'),('adapted_yolo11n','yolo',str(root/'yolo11/weights/best.pt')),('adapted_world','world',str(root/'world/weights/best.pt'))]
if (root/'world_v2/adaptation.json').exists():configs.append(('adapted_world_v2','world',str(root/'world_v2/weights/best.pt')))
if (root/'world_replay/adaptation.json').exists():configs.append(('world_replay','world',str(root/'world_replay/weights/best.pt')))
rows=[]
for name,kind,weights in configs:
 model=Detector(weights,.25) if kind=='onnx' else YOLOWorld(weights) if kind=='world' else YOLO(weights)
 if kind=='world':model.set_classes(['pipe','box','buoy','bottle'])
 tp=fp=gt=buoyfp=0
 for path in files:
  bgr=cv2.imread(str(path));h,w=bgr.shape[:2];truth=[]
  for line in (dataset/'labels/test'/(path.stem+'.txt')).read_text().splitlines():
   cls,x,y,bw,bh=map(float,line.split());truth.append({'id':str(len(truth)),'category':['pipe','box'][int(cls)],'bbox':[(x-bw/2)*w,(y-bh/2)*h,(x+bw/2)*w,(y+bh/2)*h]})
  if kind=='onnx':pred=[{'category':p['category'],'score':p['detector_score'],'bbox':p['bbox']} for p in model.predict(bgr[:,:,::-1].copy())]
  else:
   r=model.predict(bgr,conf=.25,imgsz=640,rect=False,iou=.45,device='cpu',verbose=False)[0]
   pred=[{'category':r.names[int(c)],'score':s,'bbox':b} for b,c,s in zip(r.boxes.xyxy.tolist(),r.boxes.cls.tolist(),r.boxes.conf.tolist())]
  n=len(match(pred,truth));tp+=n;fp+=len(pred)-n;gt+=len(truth);buoyfp+=sum(p['category']=='buoy' for p in pred)
 row={'model':name,'images':len(files),'tp':tp,'fp':fp,'fn':gt-tp,'buoy_false_predictions':buoyfp,'confidence':.25};rows.append(row);print(row,flush=True)
(root/'historical_regression.json').write_text(json.dumps(rows,indent=2))
