"""Lighting configuration and genuine USD parent/beam geometry checks."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from rov_lighting import load_lighting, apply_lighting
try:
    from pxr import Usd, UsdGeom, UsdLux, Gf
except ImportError:
    Usd = None


class LightingConfigTests(unittest.TestCase):
    def test_default_and_explicit_profiles(self):
        with patch.dict(os.environ, {'ROV_LIGHTING_CONFIG':''}):
            self.assertEqual(load_lighting()['mode'], 'scene')
        root=Path(__file__).resolve().parents[1]
        for mode in ('inspection','scene','off'):
            cfg=load_lighting(root/'config/lighting_profiles'/(mode+'.json'))
            self.assertEqual(cfg['mode'],mode)

    def test_invalid_patch_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'light.json'
            for value in ({'intensitty':1},{'mode':'automatic'},{'intensity':-1},
                          {'intensity':True},{'color_rgb':[1,2,0]},
                          {'positions_body_m':[]},{'positions_body_m':[[0,0,float('nan')]]},
                          {'cone_half_angle_deg':0},{'exposure':-11},{'radius_m':0}):
                with self.subTest(value=value):
                    p.write_text(json.dumps(value))
                    with self.assertRaises(ValueError):load_lighting(p)


@unittest.skipIf(Usd is None, 'run via usd_python.sh for real USD beam tests')
class LightingUsdTests(unittest.TestCase):
    def setUp(self):
        self.stage=Usd.Stage.CreateInMemory()
        self.robot=UsdGeom.Xform.Define(self.stage,'/World/ROV')
        self.legacy=UsdLux.SphereLight.Define(self.stage,'/World/ROV/InspectionLight')
        self.legacy.CreateIntensityAttr(250)
        self.cfg={**load_lighting(),'mode':'inspection'}

    def test_light_is_forward_and_follows_robot_orientation(self):
        evidence=apply_lighting(self.stage,self.cfg)
        self.assertEqual(len(evidence['authored_lights']),2)
        self.assertEqual(self.legacy.GetIntensityAttr().Get(),0)
        lamp=self.stage.GetPrimAtPath(evidence['authored_lights'][0])
        x=UsdGeom.Xformable(lamp).ComputeLocalToWorldTransform(0)
        direction=x.TransformDir(Gf.Vec3d(0,0,-1))
        self.assertLess((direction-Gf.Vec3d(1,0,0)).GetLength(),1e-6)
        self.robot.AddRotateZOp().Set(90)
        x=UsdGeom.Xformable(lamp).ComputeLocalToWorldTransform(0)
        direction=x.TransformDir(Gf.Vec3d(0,0,-1))
        self.assertLess((direction-Gf.Vec3d(0,1,0)).GetLength(),1e-6)
        self.assertEqual(UsdLux.ShapingAPI(lamp).GetShapingConeAngleAttr().Get(),50)

    def test_switch_off_restore_and_reconfigure_without_duplicate_lamps(self):
        apply_lighting(self.stage,self.cfg)
        cfg={**self.cfg,'positions_body_m':[[.36,0,.16]]}
        apply_lighting(self.stage,cfg)
        rig=self.stage.GetPrimAtPath('/World/ROV/InspectionRig')
        self.assertEqual(len(rig.GetChildren()),1)
        apply_lighting(self.stage,{**cfg,'mode':'off'})
        self.assertFalse(rig.IsActive())
        apply_lighting(self.stage,{**cfg,'mode':'scene'})
        self.assertEqual(self.legacy.GetIntensityAttr().Get(),250)
        self.assertFalse(rig.IsActive())


if __name__=='__main__':unittest.main()
