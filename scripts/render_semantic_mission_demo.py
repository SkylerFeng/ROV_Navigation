"""Render a Chinese presentation from recorded frames, never a synthetic rerun.

The overview is explicitly a presentation view with gamma correction and offline
truth labels. The camera panel uses a recorded debug image AND its same-frame
detections, with the image's own simulation timestamp visible.
"""
import argparse
import bisect
import gzip
import json
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT = '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
BOLD = '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'
BG = '#0b1424'
PANEL = '#142237'
TEXT = '#edf4ff'
MUTED = '#a8b8ce'
COLORS = ['#61d8ff', '#ffce65', '#c7a2ff']
LANCZOS = getattr(Image, 'Resampling', Image).LANCZOS
STATES = {'SCANNING': '转向扫描，寻找目标', 'SCAN_ALIGN': '转向目标观察方向',
          'APPROACHING': '已确认目标，规划并接近', 'VERIFYING': '核验距离、朝向和低速保持',
          'EXPLORING': '沿候选路径探索', 'DECIDING': '等待语义 Agent 决策',
          'READY': '准备下一动作', 'MISSION_TRANSITION': '当前段完成，停稳后切换',
          'RECOVERING': '目标丢失或受阻，重新观察', 'SUCCEEDED': '全部任务完成',
          'FAILED': '任务停止', 'WAITING': '等待传感器与规划器'}


def read_json(path):
    return json.loads(path.read_text())


def target_name(step):
    return {'yellow': '黄色', 'blue': '蓝色', 'red': '红色'}[step['color']] + {
        'pipe': '管子', 'box': '方块'}[step['category']]


class Presentation:
    def __init__(self, run, audit):
        self.run = run
        self.audit = read_json(audit)
        self.result = read_json(run / 'semantic/result.json')
        self.config = read_json(run / 'config/mission.json')
        self.effective = read_json(run / 'effective_config.json')
        self.estimated_localization=bool(self.effective.get('estimated_localization',False))
        self.pose_label='估计定位' if self.estimated_localization else '真值位姿'
        self.capture = run / 'sim/demo'
        self.metadata = read_json(self.capture / 'capture.json')
        self.frames = [json.loads(x) for x in (self.capture / 'frames.jsonl').read_text().splitlines()]
        with gzip.open(self.capture / 'debug.jsonl.gz', 'rt') as f:
            self.debug = [json.loads(x) for x in f]
        self.debug.sort(key=lambda d: d['sim_time'])
        self.debug_times = [d['sim_time'] for d in self.debug]
        self.stages = self.result['mission']['steps']
        self.fonts = {}
        self.camera_cache = (None, None)
        scene=Path(read_json(run/'manifest.json')['scene']).stem
        truth_path=ROOT/'scenes'/(scene+'.truth.json')
        truth=read_json(truth_path if truth_path.exists() else ROOT/'config/semantic/evaluation_scene.json')
        self.truth = truth['objects']
        self.obstacles = truth.get('obstacles',[])
        goals=self.config['steps']
        self.has_revisit=len({(s['category'],s['color']) for s in goals})<len(goals)
        self.samples = np.asarray(read_json(run / 'sim/run.json')['samples'])
        self.capture_missing = [f['index'] for f in self.frames if not
            (self.capture / f['overview']).is_file() or not (self.capture / f['rgb']).is_file()]
        if self.capture_missing:
            raise ValueError('Missing recorded frames: ' + str(self.capture_missing[:20]))

    def font(self, size, bold=False):
        key = size, bold
        if key not in self.fonts:
            self.fonts[key] = ImageFont.truetype(BOLD if bold else FONT, size)
        return self.fonts[key]

    def text(self, draw, xy, text, size=24, fill=TEXT, bold=False):
        draw.text(xy, str(text), font=self.font(size, bold), fill=fill)

    def header(self, im, t, speed):
        d = ImageDraw.Draw(im)
        self.text(d, (28, 18), 'ROV 连续多段语义导航', 40, bold=True)
        model = self.effective['providers'][self.result['policy']]['model'] if self.result['policy'] != 'rule' else 'rule'
        self.text(d, (30, 77), f'Highbay 实际闭环录制  ·  {model}  ·  同一次仿真 / 不重置机器人', 23, MUTED)
        self.text(d, (1400, 31), f'仿真 {t:06.1f} 秒   |   {speed:g}× 播放', 29, '#61d8ff', True)
        completed = sum(s['status'] == 'SUCCEEDED' and s['ended_s'] <= t for s in self.stages)
        current = next((i for i, s in enumerate(self.stages) if t < s['ended_s']), len(self.stages) - 1)
        width = 608
        for i, step in enumerate(self.config['steps']):
            x = 28 + i * 628
            color = COLORS[i % len(COLORS)]
            active = i == current and completed <= i
            d.rounded_rectangle((x, 124, x + width, 211), 14, fill=PANEL,
                                outline=color if active or i < completed else '#26374c', width=3)
            label = '已验证停靠' if i < completed else '正在执行' if active else '等待前段完成'
            name = ('返回 ' if i and step['category'] == self.config['steps'][0]['category'] and
                    step['color'] == self.config['steps'][0]['color'] else '') + target_name(step)
            self.text(d, (x + 18, 133), f'{i + 1:02d}   {name}', 28, color, True)
            self.text(d, (x + 18, 172), f'{label}   ·   目标表面约 {step["surface_standoff_m"]:g} 米', 20, MUTED)

    def project(self, point):
        x, y = point[:2]
        cx, cy = self.metadata['overview_center_xy_m']
        w = self.metadata['overview_width_m']
        return 28 + (x - cx + w / 2) / w * 1120, 267 + (cy + w * 720 / 1280 / 2 - y) / (w * 720 / 1280) * 630

    def render(self, frame, speed=1):
        t = frame['sim_time']
        im = Image.new('RGB', (1920, 1080), BG)
        self.header(im, t, speed)
        d = ImageDraw.Draw(im)
        self.text(d, (28, 228), '俯视场景 + 各段实测轨迹', 24, bold=True)
        self.text(d, (1180, 228), '机载相机 + 同帧检测', 24, bold=True)
        overview = Image.open(self.capture / frame['overview']).convert('RGB')
        overview = overview.point([round(255 * (x / 255) ** .62) for x in range(256)] * 3)
        im.paste(overview.resize((1120, 630), LANCZOS), (28, 267))
        d = ImageDraw.Draw(im)
        for index,obstacle in enumerate(self.obstacles):
            p=np.asarray(obstacle['position'][:2]);half=np.asarray(obstacle['size'][:2])/2
            x0,y0=self.project([p[0]-half[0],p[1]+half[1]])
            x1,y1=self.project([p[0]+half[0],p[1]-half[1]])
            d.rectangle((x0,y0,x1,y1),outline='#ff935b',width=3)
            self.text(d,(x0+5,y0+3),f'障碍 {index+1}',16,'#111c30',True)
        for i, stage in enumerate(self.stages):
            points = self.samples[(self.samples[:, 0] >= stage['started_s']) &
                                  (self.samples[:, 0] <= min(t, stage['ended_s']))]
            if len(points) > 1:
                xy = [self.project(p[1:3]) for p in points]
                d.line(xy, fill='#061221', width=10)
                d.line(xy, fill=COLORS[i % len(COLORS)], width=5)
        for obj in self.truth:
            indices=[i for i,s in enumerate(self.config['steps']) if s['category']==obj['category'] and s['color']==obj['color']]
            if not indices:
                continue
            x, y = self.project(obj['position'])
            label = '/'.join(chr(65+i) for i in indices)+' '+target_name(obj)
            d.ellipse((x - 8, y - 8, x + 8, y + 8), outline='#ffe28b', width=3)
            box = d.textbbox((x + 15, y - 12), label, font=self.font(23, True))
            d.rounded_rectangle((box[0]-6, box[1]-5, box[2]+6, box[3]+5), 4, fill=BG)
            self.text(d, (x + 15, y - 12), label, 23, '#ffe28b', True)
        x, y = self.project(frame['position'])
        d.ellipse((x-11, y-11, x+11, y+11), fill='#ffffff', outline='#10243a', width=3)
        q = frame['orientation']
        yaw = math.atan2(2*(q[0]*q[3]+q[1]*q[2]), 1-2*(q[2]*q[2]+q[3]*q[3]))
        end = (x+32*math.cos(yaw), y-32*math.sin(yaw))
        d.line([(x,y), end], fill='#ffffff', width=6)
        label_xy=(max(40,x-35),max(270,y-45))
        label_box=d.textbbox(label_xy,'ROV',font=self.font(22,True))
        d.rounded_rectangle((label_box[0]-5,label_box[1]-3,label_box[2]+5,label_box[3]+3),4,fill=BG)
        self.text(d, label_xy, 'ROV', 22, '#ffffff', True)
        j = bisect.bisect_right(self.debug_times, t) - 1
        debug = self.debug[j] if j >= 0 else {}
        cam = debug.get('camera')
        if cam:
            from semantic_debug_camera import decode_frame
            if self.camera_cache[0] != cam['sim_time']:
                self.camera_cache = cam['sim_time'], Image.fromarray(decode_frame(cam))
            image = self.camera_cache[1].copy()
            cd = ImageDraw.Draw(image)
            for det in cam['detections']:
                color = '#60ff9a' if det['localized'] else '#ffbe69'
                cd.rectangle(det['bbox'], outline=color, width=2)
                x0,y0,_,_=det['bbox']
                name = target_name(det) if det.get('color') in ('yellow','blue','red') else det['category']
                label = f'{name} {det["confidence"]:.2f}'
                tx, ty = max(0,x0), max(0,y0-25)
                box = cd.textbbox((tx,ty),label,font=self.font(17))
                cd.rectangle(box,fill='#071321')
                cd.text((tx,ty),label,font=self.font(17),fill=color)
            caption = f'检测输入原图  ·  图像仿真时间 {cam["sim_time"]:.1f}s  ·  图龄 {t-cam["sim_time"]:.1f}s'
        else:
            image = Image.open(self.capture / frame['rgb']).convert('RGB')
            caption = f'原始机载图像 {t:.1f}s  ·  等待检测记录'
        im.paste(image.resize((704,396),LANCZOS),(1180,267))
        d = ImageDraw.Draw(im)
        self.text(d,(1180,674),caption,18,MUTED)
        self.text(d,(1180,707),'框色：绿＝已定位  /  橙＝仅检测；框不等于停靠成功',18,MUTED)
        d.rounded_rectangle((1180,750,1884,898),14,fill=PANEL)
        state=debug.get('state','WAITING')
        self.text(d,(1200,764),STATES.get(state,state),29,'#61d8ff',True)
        self.text(d,(1200,810),f'状态：{state}   |   已完成 {sum(s["status"]=="SUCCEEDED" and s["ended_s"]<=t for s in self.stages)}/{len(self.config["steps"])} 段',21,TEXT)
        self.text(d,(1200,850),f'规划器：{debug.get("planner_state","等待数据")}',19,MUTED)
        self.text(d,(28,909),'俯视提亮及目标 / 障碍轮廓为离线展示，不输入导航；彩色轨迹来自本次仿真位置记录。',20,MUTED)
        self.text(d,(28,945),'停靠条件：目标身份 + 新鲜视觉 + 表面距离 + 朝向 + 低速保持；通过后才切换下一段。',23,TEXT)
        self.text(d,(28,997),f'原始相机 640×360  ·  俯视 1280×720  ·  录制采样约 5 Hz  ·  固定高度 / 理想测距与{self.pose_label}',20,MUTED)
        note=('返回同一目标允许停靠区，非返回首次精确位姿；本例不是长距离往返验证。' if self.has_revisit else
              '依次访问不同语义目标；障碍绕行和停靠结果以本次实测轨迹、物理记录与逐段审核为准。')
        self.text(d,(28,1031),note,19,MUTED)
        return im

    def ending(self):
        im=Image.new('RGB',(1920,1080),BG)
        d=ImageDraw.Draw(im)
        passed=self.audit['offline_verified']
        self.text(d,(100,75),'本次录制结果与独立审核',48,bold=True)
        self.text(d,(100,164),f'全部 {len(self.config["steps"])} 段通过严格离线审核' if passed else '本次未通过严格离线审核，请查看报告',38,'#65edba' if passed else '#ffbd71',True)
        self.text(d,(100,237),f'仿真 {self.audit["simulation_seconds"]:.1f} 秒   |   航程 {self.audit["path_length_m"]:.2f} 米   |   接触报告 {self.audit["contact_pairs"]} 对',32)
        for i,s in enumerate(self.audit['stages']):
            y=335+i*115
            d.rounded_rectangle((100,y,1820,y+90),14,fill=PANEL)
            self.text(d,(128,y+12),f'{i+1:02d}  {target_name(self.config["steps"][i])}',30,COLORS[i%3],True)
            self.text(d,(555,y+17),f'{s["duration_s"]:.1f} 秒   /   {s["path_length_m"]:.2f} 米',26)
            dist=s['final_target_surface_distance_xy_m']
            self.text(d,(1090,y+17),f'终点表面水平距 {dist:.3f} 米' if dist is not None else '目标真值不存在',26)
            self.text(d,(1630,y+17),'通过' if s['offline_verified'] else '未通过',26,'#65edba' if s['offline_verified'] else '#ffbd71')
        self.text(d,(100,751),'一次连续闭环：保留物理状态、地图与记忆；切段清除确认，再用新视觉完成停靠。',28)
        self.text(d,(100,825),f'能力边界：单次演示，不能代表成功率；使用固定高度、理想测距和{self.pose_label}。',25,MUTED)
        self.text(d,(100,875),'俯视提亮与标签仅用于展示；检测器输入、场景物体、灯光和物理参数未改。',25,MUTED)
        self.text(d,(100,960),'原始图像、全局事件、阶段结果、配置快照和审核随本次运行保存。',25,MUTED)
        return im


def main():
    p=argparse.ArgumentParser()
    p.add_argument('run',type=Path)
    p.add_argument('--audit',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise FileExistsError('Choose a new output directory')
    presentation=Presentation(a.run,a.audit)
    a.output.mkdir(parents=True)
    fps=15
    speeds=[1,2]
    writers=[]
    files=[]
    for speed in speeds:
        file=a.output/f'mission_demo_{speed}x_1080p.mp4'
        writer=cv2.VideoWriter(str(file),cv2.VideoWriter_fourcc(*'avc1'),fps,(1920,1080))
        if not writer.isOpened():raise RuntimeError('H.264 encoder unavailable')
        files.append(file)
        writers.append(writer)
    first=presentation.frames[0]['sim_time']
    last=presentation.frames[-1]['sim_time']
    counts=[0,0]
    try:
        for index,frame in enumerate(presentation.frames):
            next_t=presentation.frames[index+1]['sim_time'] if index+1<len(presentation.frames) else frame['sim_time']+.2
            for j,speed in enumerate(speeds):
                im=presentation.render(frame,speed)
                bgr=cv2.cvtColor(np.asarray(im),cv2.COLOR_RGB2BGR)
                if index==0:
                    for _ in range(fps*3):writers[j].write(bgr)
                target=round((next_t-first)/speed*fps)
                for _ in range(target-counts[j]):writers[j].write(bgr)
                counts[j]=target
            if index%100==0:print(f'Rendered {index}/{len(presentation.frames)} t={frame["sim_time"]:.1f}s',flush=True)
        end=presentation.ending()
        end.save(a.output/'result_card.png')
        bgr=cv2.cvtColor(np.asarray(end),cv2.COLOR_RGB2BGR)
        for writer in writers:
            for _ in range(fps*7):writer.write(bgr)
    finally:
        for writer in writers:writer.release()
    for i,stage in enumerate(presentation.stages):
        t=(stage['started_s']+stage['ended_s'])/2
        f=min(presentation.frames,key=lambda f:abs(f['sim_time']-t))
        presentation.render(f,1).save(a.output/f'stage_{i+1:02d}.jpg',quality=95)
    presentation.render(presentation.frames[len(presentation.frames)//2],2).save(a.output/'preview.jpg',quality=95)
    info={'source_run':str(a.run.resolve()),'audit':str(a.audit.resolve()),'output_resolution':[1920,1080],
          'encoded_fps':fps,'nominal_capture_hz':5,'frame_interpolation':False,
          'source_sim_time_range_s':[first,last], 'source_recorded_frames':len(presentation.frames),
          'missing_source_frames':presentation.capture_missing,
          'overview_timestamps':'Asynchronous viewport capture request times; sensor timestamps separately displayed.',
          'estimated_localization':presentation.estimated_localization,
          'presentation_changes':'Overview gamma 0.62 and offline target labels/obstacle outlines only; detector images unmodified apart from box/text overlay.',
          'videos':[{'file':f.name,'speed_relative_to_sim_time':s,'bytes':f.stat().st_size} for f,s in zip(files,speeds)]}
    (a.output/'video_manifest.json').write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(info,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
