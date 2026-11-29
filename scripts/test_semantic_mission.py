"""Validate ordered execution and real lifecycle hooks without a ROS graph."""
import copy
import json
import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS, MethodType
from unittest.mock import Mock, patch

import numpy as np

from semantic_config import load_task
from semantic_mission import validate_mission, MissionProgress, stage_task, invalidate_confirmation
from semantic_mission_instruction import validate_resolution


class MissionTests(unittest.TestCase):
    def config(self):
        return validate_mission({'steps':[{'category':'pipe','color':'yellow'},
                                         {'category':'box','color':'red'}]},load_task())

    def test_sequence_requires_explicit_supported_targets(self):
        for steps in ([],[{'category':'pipe','color':'yellow'}],
                      [{'category':'pipe','color':'yellow'},{'category':'buoy','color':'red'}],
                      [{'category':'pipe','color':'yellow'},{'category':'box'}]):
            with self.subTest(steps=steps),self.assertRaises(ValueError):
                validate_mission({'steps':steps},load_task())

    def test_coordinates_skip_policy_and_unsafe_ids_rejected(self):
        value=self.config()
        for patch_value in ({'failure_policy':'skip'},{'position':[0,0,1]},
                            {'transition_hold_s':0},{'timeout_sim_s':float('nan')}):
            with self.subTest(patch_value=patch_value),self.assertRaises(ValueError):
                validate_mission({**value,**patch_value},load_task())
        for step in ({'position':[1,0,1]},{'id':'../escape'},{'surface_standoff_m':.59}):
            edited=copy.deepcopy(value);edited['steps'][0].update(step)
            with self.subTest(step=step),self.assertRaises(ValueError):validate_mission(edited,load_task())

    def test_success_order_and_revisit(self):
        cfg=self.config();cfg['steps'].append({**cfg['steps'][0],'id':'return_A'})
        m=MissionProgress(validate_mission(cfg,load_task()));m.start(0.)
        for index in range(3):
            evidence={'verified':True,'category':m.step['category'],'color':m.step['color']}
            m.complete('SUCCEEDED','visual_identity_range_heading_and_hold_verified',10.+index,evidence)
            if index<2:
                self.assertEqual(m.status,'TRANSITION');m.begin_next(11.+index)
        self.assertEqual(m.status,'SUCCEEDED');self.assertEqual(m.summary()['completed_steps'],3)

    def test_wrong_target_and_report_cannot_advance(self):
        m=MissionProgress(self.config());m.start(1.)
        for reason,evidence in [('llm_says_done',{'verified':True,'category':'pipe','color':'yellow'}),
                                ('visual_identity_range_heading_and_hold_verified',{'verified':True,'category':'box','color':'red'})]:
            with self.assertRaises(ValueError):m.complete('SUCCEEDED',reason,10.,evidence)
        self.assertEqual(m.index,0);self.assertFalse(m.results)

    def test_failure_stops_at_first_incomplete_step(self):
        m=MissionProgress(self.config());m.start(1.);m.complete('FAILED','task_timeout',20.,{})
        self.assertEqual(m.status,'FAILED');self.assertEqual(m.index,0)
        with self.assertRaises(ValueError):m.begin_next(21.)

    def test_invalidation_retains_geometry_and_ids(self):
        obj={'id':'obj_005','surface_world':[1.,2.,1.],'last_seen':9.,'confirmed':True,
             'hits':20,'category_streak':20,'position_samples':[[1,2,1]],'category_evidence':['pipe']}
        memory=NS(objects={'obj_005':obj})
        invalidate_confirmation(memory)
        self.assertEqual(obj['surface_world'],[1.,2.,1.]);self.assertEqual(obj['id'],'obj_005')
        self.assertFalse(obj['confirmed']);self.assertEqual(obj['hits'],0);self.assertEqual(obj['category_evidence'],[])

    def test_stage_task_cannot_mutate_base(self):
        base=load_task();old=copy.deepcopy(base);cfg=stage_task(base,self.config()['steps'][1])
        self.assertEqual(base,old);self.assertEqual((cfg['category'],cfg['color']),('box','red'))

    def test_rejected_resolution_has_no_steps(self):
        self.assertEqual(validate_resolution({'status':'clarify','reason':'A is undefined','steps':[]})['status'],'clarify')
        with self.assertRaises(ValueError):validate_resolution({'status':'unsupported','reason':'','steps':[{}]})

    def test_unordered_request_clarifies_without_network(self):
        from semantic_mission_instruction import resolve_mission_instruction
        with patch('semantic_mission_instruction.JSONPolicy') as policy:
            record=resolve_mission_instruction('去蓝色管子和红色方块附近。','qwen',{},None,load_task())
        self.assertEqual(record['resolution']['status'],'clarify');policy.assert_not_called()

    def test_parser_rejects_invalid_supported_step_values(self):
        for step in ({'category':'buoy','color':'red','surface_standoff_m':1.},
                     {'category':'pipe','color':'blue','surface_standoff_m':True}):
            with self.assertRaises(ValueError):
                validate_resolution({'status':'accepted','reason':'','steps':[step,step]})


class LifecycleTests(unittest.TestCase):
    def fixture(self,path):
        from semantic_navigation import SemanticNavigation
        from semantic_agent import TaskAgent,load_agent
        cfg=MissionTests().config();mission=MissionProgress(cfg);mission.start(1.)
        n=NS(mission=mission,args=NS(output=path,policy='rule',regions_config=Path('config/semantic/search_regions.json')),
             cfg=stage_task(load_task(),mission.step),base_task=load_task(),base_agent=load_agent(),
             time=10.,future=None,pending_observation=None,active={'object_id':'a'},task_id='old_task',
             llm_calls=2,frames=50,mode='VERIFYING',target_anchor=[1,0,1],anchor=[0,0,1],hold_yaw=0.)
        n.now=lambda:n.time;n.record=Mock();n.hold=Mock();n.agent_complete=Mock()
        from semantic_config import load_runtime
        n.runtime=load_runtime()
        n.agent=TaskAgent(load_agent())
        n.memory=NS(objects={'b':{'id':'b','category':'box','color':'red','confirmed':True,'surface_world':[2,0,1]}},observe=lambda t:[])
        n.grid=NS(free=np.ones((2,2),bool),occupied=np.zeros((2,2),bool),inspected=np.ones((2,2),bool),
                  origin=np.array([0,0]),res=.1,scan_positions=[np.array([0,0])],visits={(0,0):1})
        n.odom=NS(pose=NS(pose=NS(position=NS(x=0.,y=0.,z=1.),orientation=NS(w=1.,x=0.,y=0.,z=0.))),
                  twist=NS(twist=NS(linear=NS(x=0.,y=0.,z=0.))))
        n.latest_verification={'verified':True,'verified_at_s':10.,'observation_time_s':9.9,
                               'hold_elapsed_s':3.,'category':'pipe','color':'yellow','position':[0,0,1]}
        n.finish=MethodType(SemanticNavigation.finish,n)
        n.agent_complete=Mock()
        return n

    def test_first_completion_does_not_publish_final_result(self):
        from semantic_mission_navigation import complete_stage
        with tempfile.TemporaryDirectory() as tmp:
            n=self.fixture(Path(tmp));self.assertTrue(complete_stage(n,'SUCCEEDED','visual_identity_range_heading_and_hold_verified'))
            self.assertEqual(n.mode,'MISSION_TRANSITION');self.assertFalse((Path(tmp)/'result.json').exists())
            self.assertTrue((Path(tmp)/'stages/01_step_01/result.json').exists())
            self.assertEqual(n.mission.index,1)

    def test_transition_keeps_map_resets_target_confirmation_and_coverage(self):
        from semantic_mission_navigation import complete_stage,advance_stage
        with tempfile.TemporaryDirectory() as tmp:
            n=self.fixture(Path(tmp));grid=n.grid;memory=n.memory
            complete_stage(n,'SUCCEEDED','visual_identity_range_heading_and_hold_verified')
            n.time=11.1;advance_stage(n,[0,0,1],0.)
            self.assertIs(n.grid,grid);self.assertIs(n.memory,memory)
            self.assertTrue(grid.free.all());self.assertFalse(grid.inspected.any())
            self.assertFalse(memory.objects['b']['confirmed']);self.assertEqual(grid.scan_positions,[])
            self.assertEqual(n.cfg['color'],'red');self.assertNotEqual(n.task_id,'old_task')
            self.assertEqual(n.mission.stage_started,11.1);self.assertEqual(n.mode,'READY')

    def test_transition_waits_while_speed_is_high(self):
        from semantic_mission_navigation import complete_stage,advance_stage
        with tempfile.TemporaryDirectory() as tmp:
            n=self.fixture(Path(tmp));complete_stage(n,'SUCCEEDED','visual_identity_range_heading_and_hold_verified')
            n.time=12.;n.odom.twist.twist.linear.x=.2;advance_stage(n,[0,0,1],0.)
            self.assertEqual(n.mode,'MISSION_TRANSITION');self.assertEqual(n.mission.status,'TRANSITION')

    def test_stale_stage_evidence_is_failure_not_skip(self):
        from semantic_mission_navigation import complete_stage
        with tempfile.TemporaryDirectory() as tmp:
            n=self.fixture(Path(tmp));n.latest_verification['observation_time_s']=.5
            self.assertFalse(complete_stage(n,'SUCCEEDED','visual_identity_range_heading_and_hold_verified'))
            self.assertEqual(n.mission.status,'FAILED');self.assertEqual(n.mission.index,0)
            self.assertFalse((Path(tmp)/'result.json').exists())

    def test_launcher_mission_check_starts_no_children(self):
        import run_semantic_trial as trial
        with (patch('sys.argv',['trial','--check-config','--mission-config','config/semantic/missions/yellow_pipe_red_box.json']),
              patch.object(trial.subprocess,'Popen') as launch,patch('builtins.print')):
            trial.main()
        launch.assert_not_called()

    def test_final_stage_only_writes_overall_success(self):
        from semantic_mission_navigation import complete_stage,advance_stage
        with tempfile.TemporaryDirectory() as tmp:
            n=self.fixture(Path(tmp));n.path=[];n.started=1.;n.last_result=''
            complete_stage(n,'SUCCEEDED','visual_identity_range_heading_and_hold_verified')
            n.time=11.1;advance_stage(n,[0,0,1],0.)
            n.time=15.;n.latest_verification={'verified':True,'verified_at_s':15.,'observation_time_s':14.9,
                'hold_elapsed_s':2.1,'category':'box','color':'red','position':[0,0,1]}
            n.finish('SUCCEEDED','visual_identity_range_heading_and_hold_verified')
            result=json.loads((Path(tmp)/'result.json').read_text())
            self.assertEqual(result['status'],'SUCCEEDED')
            self.assertEqual(result['reason'],'all_mission_stages_verified')
            self.assertEqual(result['mission']['completed_steps'],2)

    def test_failed_middle_stage_does_not_advance_to_third(self):
        from semantic_mission_navigation import complete_stage,advance_stage
        with tempfile.TemporaryDirectory() as tmp:
            n=self.fixture(Path(tmp));n.path=[];n.started=1.
            n.mission.config['steps'].append({**n.mission.config['steps'][0],'id':'third'})
            complete_stage(n,'SUCCEEDED','visual_identity_range_heading_and_hold_verified')
            n.time=11.1;advance_stage(n,[0,0,1],0.)
            n.time=20.;n.finish('FAILED','task_timeout')
            result=json.loads((Path(tmp)/'result.json').read_text())
            self.assertEqual(result['status'],'FAILED');self.assertEqual(result['mission']['completed_steps'],1)
            self.assertEqual(len(result['mission']['steps']),2)
            self.assertFalse((Path(tmp)/'stages/03_third').exists())


class LandmarkAndScanTests(unittest.TestCase):
    def test_stale_landmark_proposes_explore_never_approach(self):
        from semantic_core import ExplorationGrid
        from semantic_mission import landmark_viewpoint
        grid=ExplorationGrid([[-3,-3],[3,-3],[3,3],[-3,3]],.1,.4)
        grid.free[:]=grid.inside
        target={**load_task(),'category':'box','color':'red','surface_standoff_m':1.}
        obj={'category':'box','color':'red','class_lock':'box','last_seen':1.,'surface_world':[1.8,0,1.]}
        candidate=landmark_viewpoint(grid,[-1,0,1],[obj],target,40.)
        self.assertIsNotNone(candidate);self.assertEqual(candidate['kind'],'explore')
        self.assertNotIn('object_id',candidate)
        self.assertIsNone(landmark_viewpoint(grid,[-1,0,1],[obj],target,400.))
        grid.free[:]=False
        self.assertIsNone(landmark_viewpoint(grid,[-1,0,1],[obj],target,40.))

    def test_transition_scan_requests_next_sector_instead_of_departing(self):
        import test_semantic_recovery_ros as recovery
        n=recovery.RecoveryStateTests().fixture()
        n.mode='SCANNING';n.action_started=9.;n.previous_yaw=0.;n.scan_direction=-1.
        n.scan_accum=math.radians(121);n.mission_scan_sectors_remaining=3
        n.grid=NS(mark_scanned=Mock())
        recovery.RecoveryStateTests().tick(n)
        self.assertEqual(n.mode,'READY');self.assertFalse(n.scan_completed)
        self.assertEqual(n.mission_scan_sectors_remaining,2)
        self.assertAlmostEqual(n.next_scan_center,-math.pi/3)


if __name__=='__main__':unittest.main()
