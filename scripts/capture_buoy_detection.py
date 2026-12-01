"""Capture paired Highbay RGB images and visible object boxes for offline detection."""
import argparse
import hashlib
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / 'scenes/pool_platform_semantic.usda'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--lamp-intensity', type=float, default=250.)
    parser.add_argument('--hide-water', action='store_true', help='Diagnostic capture with water mesh hidden')
    parser.add_argument('--layouts', type=int, default=1, help='Independent randomized object layouts when greater than one')
    parser.add_argument('--seed', type=int, default=291129)
    parser.add_argument('--lamp-levels', type=float, nargs='+', help='Cycle lamp intensities across views for domain adaptation')
    parser.add_argument('--buoy-set', choices=('original', 'novel'), default='original')
    parser.add_argument('--paired-lighting', action='store_true', help='Capture every lamp level at exactly the same camera pose')
    args = parser.parse_args()
    if not 0 <= args.lamp_intensity <= 10000:
        parser.error('--lamp-intensity must be between 0 and 10000')
    if args.layouts < 1:
        parser.error('--layouts must be positive')
    if args.lamp_levels and any(not 0 <= level <= 10000 for level in args.lamp_levels):
        parser.error('--lamp-levels must be between 0 and 10000')
    source_hash = hashlib.sha256(SCENE.read_bytes()).hexdigest()
    args.output.mkdir(parents=True, exist_ok=False)

    from isaacsim import SimulationApp
    app = SimulationApp({'headless': True})
    try:
        import carb
        import isaacsim
        import numpy as np
        import omni.replicator.core as rep
        from PIL import Image
        from pxr import Gf, Sdf, UsdGeom, UsdShade
        from scipy.spatial.transform import Rotation
        from isaacsim.core.api import World
        from isaacsim.core.utils.semantics import add_update_semantics
        from isaacsim.core.utils.stage import open_stage

        # The project uses the OceanSim extension installed alongside Isaac.
        ocean = Path(os.getenv('ISAAC_SIM_PATH', '/home/ache/isaac-sim'))
        isaacsim.__path__.append(str(ocean / 'extsUser/OceanSim/isaacsim'))
        from isaacsim.oceansim.sensors.UW_Camera import UW_Camera
        from build_semantic_scene import inspection_light
        from build_scene import translate

        settings = carb.settings.get_settings()
        settings.set('/rtx/raytracing/fractionalCutoutOpacity', True)
        settings.set('/rtx/post/histogram/enabled', False)
        open_stage(str(SCENE))
        world = World(stage_units_in_meters=1., physics_dt=1/60, rendering_dt=1/30)
        stage = world.stage
        stage.SetEditTarget(stage.GetSessionLayer())
        stage.GetPrimAtPath('/World/ROV').SetActive(False)
        if args.hide_water:
            UsdGeom.Imageable(stage.GetPrimAtPath('/World/Environment/Platform/Water')).MakeInvisible()
        group = '/World/BuoyDetection'
        UsdGeom.Xform.Define(stage, group)
        colors = {
            'red': (0.8, .045, .025), 'orange': (.95, .24, .025),
            'white': (.86, .86, .86), 'blue': (.03, .17, .75),
            'green': (.04, .65, .15), 'yellow': (.95, .8, .025), 'black': (.025, .025, .025),
        }

        def part(path, shape, color, scale, position=(0, 0, 0)):
            cls = {'sphere': UsdGeom.Sphere, 'cylinder': UsdGeom.Cylinder,
                   'cone': UsdGeom.Cone, 'cube': UsdGeom.Cube}[shape]
            obj = cls.Define(stage, path)
            if shape == 'cube':
                obj.CreateSizeAttr(2.)
            else:
                obj.CreateRadiusAttr(1.)
            if shape in ('cylinder', 'cone'):
                obj.CreateHeightAttr(2.)
                obj.CreateAxisAttr('Z')
            obj.AddTranslateOp().Set(Gf.Vec3d(*position))
            obj.AddScaleOp().Set(Gf.Vec3f(*scale))
            material_path = f'{group}/Material_{color}'
            material = UsdShade.Material.Define(stage, material_path)
            shader = UsdShade.Shader.Define(stage, material_path + '/Surface')
            shader.CreateIdAttr('UsdPreviewSurface')
            shader.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).Set(
                Gf.Vec3f(*colors[color]))
            shader.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(.55)
            material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), 'surface')
            UsdShade.MaterialBindingAPI.Apply(obj.GetPrim()).Bind(material)
            return obj

        objects = {}

        def fixture(name, category, position):
            path = f'{group}/{name}'
            root = UsdGeom.Xform.Define(stage, path)
            pose = root.AddTranslateOp()
            pose.Set(Gf.Vec3d(*position))
            add_update_semantics(root.GetPrim(), category)
            objects[name] = (path, category, pose, position)
            return path

        sphere = fixture('MooringBuoy', 'buoy', (0., -.32, 1.16))
        part(sphere+'/Shell', 'sphere', 'red', (.18, .18, .19))
        part(sphere+'/Stem', 'cylinder', 'red', (.048, .048, .045), (0, 0, .2))
        marker = fixture('MarkerBuoy', 'buoy', (0., .33, 1.39))
        part(marker+'/Shell', 'sphere', 'orange', (.12, .12, .19))
        part(marker+'/WhiteBand', 'cylinder', 'white', (.118, .118, .027))
        part(marker+'/Stem', 'cylinder', 'orange', (.031, .031, .05), (0, 0, .2))
        bottle = fixture('Bottle', 'bottle', (.24, .78, .93))
        part(bottle+'/Body', 'cylinder', 'white', (.061, .061, .12))
        part(bottle+'/Shoulder', 'cone', 'white', (.061, .061, .025), (0, 0, .145))
        part(bottle+'/Neck', 'cylinder', 'white', (.026, .026, .03), (0, 0, .165))
        part(bottle+'/Cap', 'cylinder', 'blue', (.03, .03, .018), (0, 0, .199))
        for name, category, xyz in (
            ('YellowPipe', 'pipe', (.12, -.95, .96)),
            ('RedBox', 'box', (.2, .03, .87)),
        ):
            path = f'/World/SemanticObjects/{name}'
            prim = stage.GetPrimAtPath(path)
            translate_op = next(op for op in UsdGeom.Xformable(prim).GetOrderedXformOps()
                             if op.GetOpType() == UsdGeom.XformOp.TypeTranslate)
            translate_op.Set(Gf.Vec3d(*xyz))
            add_update_semantics(prim, category)
            objects[name] = (path, category, translate_op, xyz)
        for name in ('BluePipe', 'YellowBox'):
            UsdGeom.Imageable(stage.GetPrimAtPath(f'/World/SemanticObjects/{name}')).MakeInvisible()

        hard_negative = fixture('RedBall', 'distractor', (.2, -.4, 1.14))
        part(hard_negative+'/Shell', 'sphere', 'red', (.15, .15, .15))
        UsdGeom.Imageable(stage.GetPrimAtPath(hard_negative)).MakeInvisible()
        shape_descriptions = {}
        if args.buoy_set == 'novel':
            from buoy_shape_library import build_novel_buoys
            shape_descriptions = build_novel_buoys(fixture, part, stage)
        buoy_ids = list(shape_descriptions) if shape_descriptions else ['MooringBuoy', 'MarkerBuoy']
        scales = {name: UsdGeom.Xformable(stage.GetPrimAtPath(path)).AddScaleOp(opSuffix='variation')
                  for name, (path, _, _, _) in objects.items()}

        cam = UW_Camera('/World/BuoyExperimentCamera', resolution=(640, 360))
        lamp = inspection_light(stage, '/World/BuoyExperimentLamp', [0., 0., 1.])
        lamp.GetIntensityAttr().Set(args.lamp_intensity)
        world.reset()
        cam.set_focal_length(cam.get_horizontal_aperture()/2)
        cam.set_clipping_range(.08, 15.)
        cam.initialize(viewport=False, max_range=8.)
        annot = rep.AnnotatorRegistry.get_annotator('instance_segmentation',
                                                    init_params={'colorize': False})
        annot.attach(cam._render_product_path)
        for folder in ('underwater', 'reference'):
            (args.output/folder).mkdir()
        rows = []

        def capture_view(view, label, sideways, height, distance, present, layout, intensity_override=None):
            intensity = (intensity_override if intensity_override is not None else
                         args.lamp_levels[len(rows) % len(args.lamp_levels)] if args.lamp_levels else args.lamp_intensity)
            lamp.GetIntensityAttr().Set(intensity)
            x, y = -distance*np.cos(sideways), distance*np.sin(sideways)
            cp = np.array([x, y, height])
            target = np.array([0., 0., 1.17 if label == 'upward' else 1.1])
            forward = target - cp
            forward /= np.linalg.norm(forward)
            right = np.cross(forward, [0., 0., 1.])
            right /= np.linalg.norm(right)
            down = np.cross(forward, right)
            q = Rotation.from_matrix(np.column_stack((right, down, forward))).as_quat()
            cam.set_world_pose(cp, q[[3, 0, 1, 2]], camera_axes='ros')
            translate(lamp, cp + .05*forward)
            for _ in range(55 if not rows else 14):
                world.render()
            cam.render()
            rgb = cam._uw_frame[:, :, :3].copy()
            clear = cam._rgba_annot.get_data().numpy()[:, :, :3].copy()
            segmentation = annot.get_data()
            labels = segmentation['info']['idToLabels']
            mask = np.asarray(segmentation['data']).squeeze()
            if mask.shape != rgb.shape[:2]:
                raise ValueError(f'Invalid segmentation shape {mask.shape}')
            visible = []
            for name, (path, category, pose, _) in objects.items():
                position = np.asarray(pose.Get())
                ids = [int(i) for i, label_value in labels.items() if path in str(label_value)]
                ys, xs = np.where(np.isin(mask, ids))
                if len(xs) >= 35:
                    visible.append({
                        'id': name, 'category': category, 'pixels': len(xs),
                        'shape': name,
                        'distance_m': float(np.linalg.norm(cp-position)),
                        'bbox': [int(xs.min()), int(ys.min()), int(xs.max()+1), int(ys.max()+1)],
                    })
            if any(o['category']=='buoy' for o in visible) != present:
                raise RuntimeError(f'Unexpected buoy visibility at {view}: {visible}')
            Image.fromarray(rgb).save(args.output/'underwater'/f'{view}.png')
            Image.fromarray(clear).save(args.output/'reference'/f'{view}.png')
            rows.append({'view': view, 'angle': label, 'buoys_present': present,
                         'camera_xyz': cp.tolist(), 'nominal_distance_m': distance,
                         'objects': visible, 'layout_id': layout, 'lamp_intensity_usd': intensity})
            print('CAPTURED', view, [(o['id'], o['pixels']) for o in visible], flush=True)

        rng = np.random.default_rng(args.seed)
        for layout in range(args.layouts):
            pair_index = layout % (len(buoy_ids)//2)
            active_buoys = set(buoy_ids[2*pair_index:2*pair_index+2])
            randomized = args.layouts > 1
            for name, (path, category, pose, position) in objects.items():
                if randomized:
                    jitter = rng.uniform([-.18, -.16, -.045], [.18, .16, .035])
                    center = np.asarray(position) + jitter
                    pose.Set(Gf.Vec3d(*center))
                    size = float(rng.uniform(.85, 1.12))
                    scales[name].Set(Gf.Vec3f(size))
            for present in (True, False):
                for name, (path, category, _, _) in objects.items():
                    if category == 'buoy':
                        imageable = UsdGeom.Imageable(stage.GetPrimAtPath(path))
                        imageable.MakeVisible() if present and name in active_buoys else imageable.MakeInvisible()
                if randomized:
                    imageable = UsdGeom.Imageable(stage.GetPrimAtPath(hard_negative))
                    imageable.MakeInvisible() if present else imageable.MakeVisible()
                distances = (1., 2., 3.) if not randomized else tuple(rng.uniform(.95, 3.2, 3))
                for distance_index, distance in enumerate(distances):
                    views = (('level', 0., 1.1), ('oblique', -.22, 1.1), ('upward', .16, .87))
                    for label, sideways, height in views:
                        if not present and label == 'oblique':
                            continue
                        if randomized:
                            sideways += float(rng.uniform(-.13, .13))
                            height += float(rng.uniform(-.025, .025))
                        base_view = f'{"targets" if present else "negative"}_{label}_{distance:.0f}m'
                        view = (base_view if not randomized else
                                f'layout{layout:03d}_{"targets" if present else "negative"}_{label}_{distance_index}')
                        if args.paired_lighting:
                            for intensity in args.lamp_levels or [args.lamp_intensity]:
                                capture_view(view+f'_lamp{intensity:g}', label, sideways, height, distance, present, layout, intensity)
                        else:
                            capture_view(view, label, sideways, height, distance, present, layout)

        for path, category, _, _ in objects.values():
            imageable = UsdGeom.Imageable(stage.GetPrimAtPath(path))
            imageable.MakeInvisible() if category == 'distractor' else imageable.MakeVisible()
        stage.GetSessionLayer().Export(str(args.output/'scene_session.usda'))
        meta = {
            'scene': str(SCENE.relative_to(ROOT)), 'scene_sha256': source_hash,
            'scene_sha256_after': hashlib.sha256(SCENE.read_bytes()).hexdigest(),
            'resolution': [640, 360], 'water_surface_z_m': 1.5,
            'lamp_intensity_usd': args.lamp_intensity,
            'hide_water': args.hide_water, 'layouts': args.layouts, 'seed': args.seed,
            'lamp_levels': args.lamp_levels,
            'buoy_set': args.buoy_set, 'paired_lighting': args.paired_lighting,
            'shape_descriptions': shape_descriptions,
            'shape_library_sha256': hashlib.sha256((ROOT/'scripts/buoy_shape_library.py').read_bytes()).hexdigest() if shape_descriptions else None,
            'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'camera_intrinsics': cam.get_intrinsics_matrix().tolist(),
            'water_attenuation_rgb': list(cam._atten_coeff),
            'water_backscatter_coeff_rgb': list(cam._backscatter_coeff),
            'water_veiling_rgb': list(cam._backscatter_value),
            'renderer': {key: settings.get(key) for key in (
                '/rtx/rendermode', '/rtx/post/tonemap/op', '/rtx/post/histogram/enabled')},
            'frames': rows,
            'limitations': [
                'Static hand-built proxy geometry; no buoy hydrodynamics or drifting.',
                'Visible instance masks label physical objects only; water reflections are unlabelled.',
                'Reference is the same rendered frame before OceanSim optical processing, not an in-air photograph.',
                'Lamp intensity is a USD rendering parameter, not physical watts or calibrated illuminance.',
            ],
        }
        (args.output/'annotations.json').write_text(json.dumps(meta, indent=2)+'\n')
        cam.close()
    except Exception:
        import traceback
        traceback.print_exc()
        raise
    finally:
        app.close()


if __name__ == '__main__':
    main()
