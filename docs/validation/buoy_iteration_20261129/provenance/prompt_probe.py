import json,sys,time
from pathlib import Path
import cv2,torch
from ultralytics import YOLOWorld
sys.path.insert(0,'scripts')
from evaluate_buoy_detection import overlap

torch.set_num_threads(2)
cap=Path('logs/buoy_detection_20261128/capture_bright')
frames=[f for f in json.load(open(cap/'annotations.json'))['frames'] if f['angle']=='level']
words=['buoy','floating buoy','mooring buoy','fishing float','red buoy','a red buoy','orange buoy','ball','sphere','red ball','bottle']
m=YOLOWorld('logs/buoy_models/yolov8s-worldv2.pt');rows=[]
for word in words:
 m.set_classes([word,'pipe','box','bottle'] if word!='bottle' else ['buoy','pipe','box','bottle'])
 for f in frames:
  r=m.predict(str(cap/'underwater'/(f['view']+'.png')),conf=.01,imgsz=640,rect=False,device='cpu',verbose=False)[0]
  ds=[{'name':r.names[int(c)],'score':s,'bbox':b} for b,c,s in zip(r.boxes.xyxy.tolist(),r.boxes.cls.tolist(),r.boxes.conf.tolist())]
  for o in f['objects']:
   if o['category']!='buoy':continue
   hits=[d for d in ds if d['name']==word and overlap(d['bbox'],o['bbox'])>=.5]
   rows.append({'word':word,'view':f['view'],'object':o['id'],'score':max([h['score'] for h in hits],default=0)})
 print(word,[(x['view'],x['object'],round(x['score'],3)) for x in rows if x['word']==word],flush=True)
Path('logs/buoy_iteration_20261129/prompt_probe.json').write_text(json.dumps(rows,indent=2))
