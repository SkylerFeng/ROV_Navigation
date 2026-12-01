"""Configurable USD robot lights; no image-space brightness substitution.

USD normalized intensity is a renderer control, not a calibrated underwater
lamp wattage. OceanSim's postprocess does not model lamp-path scattering.
"""
import json
import os
from pathlib import Path
from semantic_config import merge_known, number

ROOT = Path(__file__).resolve().parents[1]


def load_lighting(path=None):
    cfg = json.loads((ROOT/'config/lighting.json').read_text())
    path = path or os.environ.get('ROV_LIGHTING_CONFIG')
    if path:
        patch = json.loads(Path(path).read_text())
        if not isinstance(patch, dict):
            raise ValueError('lighting: expected a JSON object')
        cfg = merge_known(cfg, patch, 'lighting')
    if cfg['mode'] not in ('scene', 'off', 'inspection'):
        raise ValueError('lighting.mode: expected scene, off or inspection')
    number(cfg['intensity'], 'lighting.intensity', high=100000, allow_zero=True)
    number(cfg['exposure'], 'lighting.exposure', low=-10, high=10, allow_zero=True)
    number(cfg['radius_m'], 'lighting.radius_m', high=.2)
    number(cfg['cone_half_angle_deg'], 'lighting.cone_half_angle_deg', high=90)
    number(cfg['cone_softness'], 'lighting.cone_softness', high=1, allow_zero=True)
    if not isinstance(cfg['disable_scene_inspection_light'], bool):
        raise ValueError('lighting.disable_scene_inspection_light must be boolean')
    color=cfg['color_rgb']
    if not isinstance(color, list) or len(color)!=3:
        raise ValueError('lighting.color_rgb must have three channels')
    for c in color:
        number(c, 'lighting.color_rgb', high=1, allow_zero=True)
    positions=cfg['positions_body_m']
    if not isinstance(positions,list) or not 1<=len(positions)<=4:
        raise ValueError('lighting.positions_body_m needs 1 to 4 mounts')
    for position in positions:
        if not isinstance(position,list) or len(position)!=3:
            raise ValueError('lighting mount must have three coordinates')
        for coordinate in position:
            number(coordinate,'lighting.mount',low=-2,high=2,allow_zero=True)
    return cfg


def apply_lighting(stage, cfg, robot_path='/World/ROV'):
    """Attach forward (-Z rotated to body +X) lights to a rigid body."""
    from pxr import Gf, UsdGeom, UsdLux
    if not stage.GetPrimAtPath(robot_path):
        raise ValueError('Lighting parent is missing: '+robot_path)
    legacy=stage.GetPrimAtPath(robot_path+'/InspectionLight')
    rig_path=robot_path+'/InspectionRig'
    if legacy and legacy.GetCustomDataByKey('rovOriginalIntensity') is None:
        legacy.SetCustomDataByKey('rovOriginalIntensity', float(UsdLux.LightAPI(legacy).GetIntensityAttr().Get()))
    old=stage.GetPrimAtPath(rig_path)
    if old:
        old.SetActive(False)
    if cfg['mode']=='scene':
        if legacy:
            UsdLux.LightAPI(legacy).GetIntensityAttr().Set(legacy.GetCustomDataByKey('rovOriginalIntensity'))
        return {'mode':'scene','legacy_light_present':bool(legacy),'authored_lights':[],'config':cfg}
    if legacy and cfg['disable_scene_inspection_light']:
        UsdLux.LightAPI(legacy).GetIntensityAttr().Set(0.)
    evidence={'mode':cfg['mode'],'legacy_light_present':bool(legacy),
              'legacy_light_disabled':bool(legacy and cfg['disable_scene_inspection_light']),
              'authored_lights':[],'config':cfg,
              'limitations':'USD lights before OceanSim optical postprocess; no explicit light-to-target water attenuation or volumetric backscatter.'}
    if cfg['mode']=='off':
        return evidence
    rig=UsdGeom.Xform.Define(stage,rig_path)
    rig.GetPrim().SetActive(True)
    UsdGeom.Imageable(rig.GetPrim()).MakeVisible()
    for child in rig.GetPrim().GetChildren():
        child.SetActive(False)
    for index,position in enumerate(cfg['positions_body_m']):
        path=rig_path+'/Lamp_'+str(index)
        light=UsdLux.SphereLight.Define(stage,path)
        light.GetPrim().SetActive(True)
        light.CreateIntensityAttr(float(cfg['intensity']))
        light.CreateExposureAttr(float(cfg['exposure']))
        light.CreateNormalizeAttr(True)
        light.CreateRadiusAttr(float(cfg['radius_m']))
        light.CreateColorAttr(Gf.Vec3f(*cfg['color_rgb']))
        light.CreateEnableColorTemperatureAttr(False)
        xform=UsdGeom.Xformable(light.GetPrim())
        xform.ClearXformOpOrder()
        xform.AddTranslateOp().Set(Gf.Vec3d(*position))
        xform.AddRotateYOp().Set(-90.)
        shaping=UsdLux.ShapingAPI.Apply(light.GetPrim())
        shaping.CreateShapingConeAngleAttr(float(cfg['cone_half_angle_deg']))
        shaping.CreateShapingConeSoftnessAttr(float(cfg['cone_softness']))
        evidence['authored_lights'].append(path)
    return evidence
