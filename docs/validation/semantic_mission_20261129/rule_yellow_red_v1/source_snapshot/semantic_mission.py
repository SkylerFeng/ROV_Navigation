"""Ordered semantic goals in one simulation; no goal coordinates or scene truth."""
import copy
import math
import re

from semantic_config import read_object, number, validate_task

ROOT_KEYS = {'version', 'instruction', 'timeout_sim_s', 'transition_hold_s', 'failure_policy', 'steps'}
STEP_KEYS = {'id', 'instruction', 'category', 'color', 'surface_standoff_m', 'timeout_sim_s', 'search_region'}


def validate_mission(value, base_task):
    if not isinstance(value, dict) or set(value)-ROOT_KEYS:
        raise ValueError('mission: unknown fields')
    if type(value.get('version', 1)) is not int or value.get('version', 1) != 1:
        raise ValueError('mission.version must be 1')
    if value.get('failure_policy', 'stop') != 'stop':
        raise ValueError('mission: only stop-on-failure is supported')
    steps = value.get('steps')
    if not isinstance(steps, list) or not 2 <= len(steps) <= 8:
        raise ValueError('mission.steps requires 2..8 ordered targets')
    instruction = value.get('instruction', 'Sequential semantic navigation')
    if not isinstance(instruction, str) or not instruction.strip() or len(instruction)>2000:
        raise ValueError('mission.instruction requires 1..2000 characters')
    normalized = []
    ids = set()
    for index, item in enumerate(steps):
        if not isinstance(item, dict) or set(item)-STEP_KEYS:
            raise ValueError('mission step: unknown fields; world coordinates are forbidden')
        if item.get('category') not in ('pipe', 'box') or item.get('color') not in ('yellow', 'blue', 'red'):
            raise ValueError('mission step requires an explicit supported category and color')
        identifier = item.get('id', f'step_{index+1:02d}')
        if not isinstance(identifier,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,39}', identifier) or identifier in ids:
            raise ValueError('mission step IDs must be unique safe identifiers')
        ids.add(identifier)
        distance = item.get('surface_standoff_m', base_task['surface_standoff_m'])
        number(distance, 'mission.surface_standoff_m', low=.6, high=1.5, allow_zero=True)
        timeout = item.get('timeout_sim_s', base_task['timeout_sim_s'])
        number(timeout, 'mission.step.timeout_sim_s', high=3600)
        text = item.get('instruction', f"Find {item['color']} {item['category']} and hold {distance:g} m from its surface.")
        if not isinstance(text,str) or not text.strip() or len(text)>2000:
            raise ValueError('mission step instruction requires 1..2000 characters')
        region = item.get('search_region')
        if region is not None and (not isinstance(region,str) or not region.strip()):
            raise ValueError('mission search_region must be a nonempty name or null')
        normalized.append({'id':identifier, 'instruction':text, 'category':item['category'],
                           'color':item['color'], 'surface_standoff_m':distance,
                           'timeout_sim_s':timeout, 'search_region':region})
    hold = value.get('transition_hold_s', 1.)
    number(hold, 'mission.transition_hold_s', low=.5, high=10, allow_zero=True)
    timeout = value.get('timeout_sim_s', sum(s['timeout_sim_s'] for s in normalized)+hold*(len(steps)-1))
    number(timeout, 'mission.timeout_sim_s', high=30000)
    return {'version':1, 'instruction':instruction, 'timeout_sim_s':timeout,
            'transition_hold_s':hold, 'failure_policy':'stop', 'steps':normalized}


def load_mission(path, base_task):
    return validate_mission(read_object(path), base_task)


def stage_task(base_task, step):
    task = copy.deepcopy(base_task)
    task.update({k:step[k] for k in ('instruction','category','color','surface_standoff_m','timeout_sim_s')})
    return validate_task(task)


def stage_agent(base_agent, step, regions_path):
    from semantic_agent import resolve_region
    cfg = copy.deepcopy(base_agent)
    # A previous stage's region and exhaustion state must never leak into a new target.
    cfg.update(region_name=None, coarse_region_xyxy=None, alternative_regions=[])
    if step['search_region'] is not None:
        cfg = resolve_region(cfg, step['search_region'], regions_path)
    return cfg


def invalidate_confirmation(memory):
    """Keep track IDs/positions, require new consecutive evidence for this stage."""
    for obj in memory.objects.values():
        obj.update(confirmed=False, hits=0, category_streak=0, category_evidence=[],
                   position_samples=[], support_requirements=[])


class MissionProgress:
    def __init__(self, config):
        self.config=copy.deepcopy(config)
        self.index=0
        self.results=[]
        self.started=None
        self.stage_started=None
        self.status='PENDING'

    @property
    def step(self):
        return self.config['steps'][self.index]

    def start(self, now):
        if self.status != 'PENDING':
            raise ValueError('mission already started')
        self.started=self.stage_started=float(now)
        self.status='RUNNING'

    def complete(self, status, reason, now, evidence):
        if self.status != 'RUNNING' or self.stage_started is None:
            raise ValueError('no active mission stage')
        if status not in ('SUCCEEDED','FAILED'):
            raise ValueError('invalid mission stage status')
        if status=='SUCCEEDED' and (reason!='visual_identity_range_heading_and_hold_verified' or
                                    not evidence.get('verified') or
                                    evidence.get('category')!=self.step['category'] or
                                    evidence.get('color')!=self.step['color']):
            raise ValueError('stage success needs current-target completion evidence')
        item={'index':self.index+1,'step_id':self.step['id'],'target':copy.deepcopy(self.step),
              'status':status,'reason':reason,'started_s':self.stage_started,'ended_s':float(now),
              'duration_s':max(0.,now-self.stage_started),'evidence':copy.deepcopy(evidence)}
        self.results.append(item)
        if status=='FAILED':
            self.status='FAILED'
        elif self.index+1==len(self.config['steps']):
            self.status='SUCCEEDED'
        else:
            self.index+=1
            self.stage_started=None
            self.status='TRANSITION'
        return item

    def begin_next(self, now):
        if self.status!='TRANSITION':
            raise ValueError('mission not ready for next stage')
        self.stage_started=float(now)
        self.status='RUNNING'

    def summary(self):
        return {'instruction':self.config['instruction'],'status':self.status,
                'current_step':self.index+1,'total_steps':len(self.config['steps']),
                'completed_steps':sum(r['status']=='SUCCEEDED' for r in self.results),
                'started_s':self.started,'stage_started_s':self.stage_started,
                'failure_policy':'stop','steps':copy.deepcopy(self.results)}
