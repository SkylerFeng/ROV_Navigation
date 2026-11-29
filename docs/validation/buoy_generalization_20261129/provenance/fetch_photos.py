import json,hashlib,time
from pathlib import Path
import requests
from PIL import Image,ImageOps,ImageDraw
r=Path('logs/buoy_generalization_20261129');out=r/'real_photos';out.mkdir(exist_ok=True)
data=json.loads((r/'commons_search.json').read_text())
pages=list(data['query']['pages'].values())
keys=['Badentarbat','Buoy on the Nile','Charlie buoy','Darwin','KrakenBuoy','Orange buoy','Submerged buoy','Waltershofer']
rows=[]
for index,key in enumerate(keys):
 p=next(p for p in pages if key in p['title']);i=p['imageinfo'][0];url=i.get('thumburl',i['url'])
 path=out/f'photo{index:02d}.jpg'
 if path.exists():
  payload=path.read_bytes()
 else:
  response=requests.get(url,headers={'User-Agent':'ROVNavigationResearch/1.0'},timeout=20)
  if not response.ok:
   print('DOWNLOAD_SKIPPED',p['title'],response.status_code,flush=True);continue
  payload=response.content;path.write_bytes(payload)
 im=Image.open(path);im.load()
 row={'id':f'photo{index:02d}','title':p['title'],'source_page':i['descriptionurl'],'image_url':url,'path':str(path),'resolution':list(im.size),'sha256':hashlib.sha256(payload).hexdigest(),'metadata':i['extmetadata']}
 rows.append(row);print(row['id'],row['title'],im.size,flush=True)
 time.sleep(1.)
(out/'sources.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False)+'\n')
canvas=Image.new('RGB',(1200,4*390),'white');draw=ImageDraw.Draw(canvas)
for index,row in enumerate(rows):
 im=Image.open(row['path']).convert('RGB');tile=ImageOps.contain(im,(590,340));x=(index%2)*600;y=(index//2)*390
 canvas.paste(tile,(x,y+25));draw.text((x+5,y+5),row['id']+' '+row['title'][:65],fill='black');draw.text((x+5,y+368),str(row['resolution']),fill='black')
canvas.save(out/'contact_sheet.jpg')
