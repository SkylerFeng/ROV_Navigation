"""Mission audit must check every stop and distinguish reports from contact."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from analyze_semantic_mission import analyze, contact_evidence, ROOT
from semantic_config import load_task


class MissionAuditTests(unittest.TestCase):
    def fixture(self,root):
        for folder in ('semantic','config','sim'):(root/folder).mkdir()
        catalogue=json.loads((ROOT/'config/semantic/evaluation_scene.json').read_text())['objects']
        target=next(x for x in catalogue if x['id']=='RedBox')
        angle=np.deg2rad(target['yaw']);rotation=np.array([[np.cos(angle),-np.sin(angle),0],
                                                        [np.sin(angle),np.cos(angle),0],[0,0,1]])
        surface=(np.asarray(target['position'])+rotation@np.array([0,.19,0])).tolist()
        position=(np.asarray(target['position'])+rotation@np.array([0,1.19,0])).tolist()
        task={**load_task(),'color':'red','category':'box','surface_standoff_m':1.}
        stages=[];events=[]
        for i,(start,end) in enumerate(((1.,5.),(6.,10.))):
            ident='stage_'+str(i+1)
            stages.append({'index':i+1,'step_id':ident,'task':task,'status':'SUCCEEDED',
                'reason':'visual_identity_range_heading_and_hold_verified','started_s':start,
                'ended_s':end,'duration_s':end-start,'llm_calls':0,
                'evidence':{'verified':True,'category':'box','color':'red','position':position,
                            'speed_m_s':.001,'heading_error_deg':1.,'distance_m':1.,
                            'verified_at_s':end,'observation_time_s':end-.1,'hold_elapsed_s':2.1}})
            events.append({'event':'perception','sim_time':end-.1,
                           'detections':[{'category':'box','color':'red','surface_world':surface}]})
        result={'policy':'rule','status':'SUCCEEDED','reason':'all_mission_stages_verified',
                'simulation_seconds':9.,'llm_calls':0,'path':[[t,*position] for t in (1.,5.,6.,10.)],
                'mission':{'steps':stages,'completed_steps':2}}
        (root/'semantic/result.json').write_text(json.dumps(result))
        (root/'semantic/events.jsonl').write_text('\n'.join(json.dumps(e) for e in events))
        (root/'config/mission.json').write_text(json.dumps({'steps':[{'id':s['step_id'],
            'category':'box','color':'red'} for s in stages]}))
        (root/'sim/run.json').write_text(json.dumps({'samples':result['path'],'contacts':[]}))
        (root/'manifest.json').write_text(json.dumps({'scene':'scenes/pool_platform_semantic.usda'}))
        np.savez(root/'semantic/map.npz',free=np.ones((2,2)),occupied=np.zeros((2,2)),origin=[0,0],res=.1)
        return result

    def test_every_stage_must_have_fresh_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);result=self.fixture(root)
            with patch('builtins.print'):audit=analyze(root,root/'good')
            self.assertTrue(audit['offline_verified']);self.assertEqual(len(audit['stages']),2)
            result['mission']['steps'][1]['evidence']['observation_time_s']=4.9
            (root/'semantic/result.json').write_text(json.dumps(result))
            with patch('builtins.print'):audit=analyze(root,root/'stale')
            self.assertFalse(audit['offline_verified'])
            self.assertTrue(audit['stages'][0]['offline_verified'])
            self.assertFalse(audit['stages'][1]['offline_verified'])

    def test_proximity_report_keeps_strict_failure_without_claiming_impulse(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);result=self.fixture(root)
            contacts=[{'first_time':7.,'last_time':8.,'min_separation_m':.1,'max_impulse_norm':0.}]
            (root/'sim/run.json').write_text(json.dumps({'samples':result['path'],'contacts':contacts}))
            with patch('builtins.print'):audit=analyze(root,root/'report')
            self.assertFalse(audit['offline_verified'])
            self.assertEqual(audit['contact_evidence'],'positive_separation_zero_impulse_only')
            self.assertTrue(audit['stages'][0]['offline_verified'])
            self.assertFalse(audit['stages'][1]['offline_verified'])

    def test_missing_target_failure_is_auditable(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);result=self.fixture(root)
            result['status']='FAILED';result['mission']['completed_steps']=1
            stage=result['mission']['steps'][1];stage['status']='FAILED';stage['evidence']={}
            stage['task']['category']='pipe';stage['task']['color']='red'
            (root/'semantic/result.json').write_text(json.dumps(result))
            mission=json.loads((root/'config/mission.json').read_text())
            mission['steps'][1].update(category='pipe',color='red')
            (root/'config/mission.json').write_text(json.dumps(mission))
            with patch('builtins.print'):audit=analyze(root,root/'missing')
            self.assertFalse(audit['offline_verified'])
            self.assertFalse(audit['stages'][1]['target_present_in_offline_truth'])

    def test_estimated_localization_uses_physics_for_distance(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);result=self.fixture(root)
            (root/'effective_config.json').write_text(json.dumps({'estimated_localization':True}))
            with patch('builtins.print'):audit=analyze(root,root/'estimated_good')
            self.assertTrue(audit['offline_verified'])
            self.assertEqual(audit['trajectory_source'],'simulator_truth_offline')
            physics=json.loads((root/'sim/run.json').read_text())
            for row in physics['samples']:row[1]+=2.
            (root/'sim/run.json').write_text(json.dumps(physics))
            with patch('builtins.print'):audit=analyze(root,root/'estimated_wrong')
            self.assertFalse(audit['offline_verified'])
            self.assertGreater(audit['stages'][0]['independent_sim_position_error_m'],1.)
            self.assertGreater(audit['stages'][0]['final_target_surface_distance_xy_m'],1.5)

    def test_impulse_and_missing_contact_data_are_separate(self):
        self.assertEqual(contact_evidence([]),'no_reports')
        self.assertEqual(contact_evidence([{'max_impulse_norm':.01}]),'penetration_or_impulse_recorded')
        self.assertEqual(contact_evidence([{}]),'insufficient_separation_evidence')


if __name__=='__main__':unittest.main()
