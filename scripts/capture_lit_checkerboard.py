"""Render a temporary physical checkerboard in the existing underwater stage.

Only the in-memory session layer is edited. RGB corner detection is performed
later without consulting the recorded board pose. No synthetic image points are
substituted for detected corners. The camera remains an ideal pinhole camera.
"""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--scene',type=Path,default=Path('scenes/pool_platform_semantic_blue_search.usda'))
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--views',type=int,default=24)
    p.add_argument('--warmup',type=int,default=16)
    a = p.parse_args()
    if a.output.exists(): raise FileExistsError('Use a fresh capture directory')
    if a.views < 12: raise ValueError('At least 12 poses required')
    from isaacsim import SimulationApp
    app = SimulationApp({'headless':True})
    try:
        import numpy as np
        from PIL import Image
        import carb
        from pxr import Gf, Usd, UsdGeom, UsdShade, UsdPhysics, Sdf
        from isaacsim.core.api import World
        from isaacsim.core.prims import SingleXFormPrim
        from isaacsim.core.utils.stage import open_stage
        import isaacsim
        isaacsim.__path__.append('/home/ache/isaac-sim/extsUser/OceanSim/isaacsim')
        from isaacsim.oceansim.sensors.UW_Camera import UW_Camera
        from rov_lighting import load_lighting, apply_lighting
        root = Path(__file__).resolve().parents[1]
        source_hash = hashlib.sha256(a.scene.read_bytes()).hexdigest()
        settings = carb.settings.get_settings()
        settings.set('/rtx/raytracing/fractionalCutoutOpacity', True)
        settings.set('/rtx/post/histogram/enabled', False)
        open_stage(str(a.scene.resolve()))
        world = World(stage_units_in_meters=1.,physics_dt=1/60,rendering_dt=1/30)
        stage = world.stage
        stage.SetEditTarget(stage.GetSessionLayer())
        UsdPhysics.RigidBodyAPI(stage.GetPrimAtPath('/World/ROV')).GetRigidBodyEnabledAttr().Set(False)
        robot = world.scene.add(SingleXFormPrim('/World/ROV',name='calibration_rov'))
        cam = UW_Camera('/World/ROV/CalibrationCamera',resolution=(640,360))
        world.reset()
        robot.set_world_pose(np.array([-2.,0.,.9]),np.array([1.,0.,0.,0.]))
        cam.set_local_pose(translation=np.array([.3,0.,.1]),orientation=np.array([1.,0.,0.,0.]),camera_axes='world')
        # Match the previous paired capture and its recorded CameraInfo exactly.
        cam.set_focal_length(cam.get_horizontal_aperture()/2)
        cam.set_clipping_range(.08,15.)
        cam.initialize(viewport=False,max_range=8.)
        for path in ('/World/Markers',):
            prim = stage.GetPrimAtPath(path)
            if prim: UsdGeom.Imageable(prim).MakeInvisible()
        board = UsdGeom.Xform.Define(stage,'/World/OfflineCalibrationBoard')
        transform = board.AddTransformOp()
        square, cols, rows = .08, 9, 6
        # Ten by seven actual mesh squares, no emissive texture or image overlay.
        for parity in (0,1):
            path = '/World/OfflineCalibrationBoard/Material'+str(parity)
            mat = UsdShade.Material.Define(stage,path)
            shader = UsdShade.Shader.Define(stage,path+'/Surface')
            shader.CreateIdAttr('UsdPreviewSurface')
            value = .025 if parity == 0 else .8
            shader.CreateInput('diffuseColor',Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(value))
            shader.CreateInput('roughness',Sdf.ValueTypeNames.Float).Set(.95)
            shader.CreateInput('metallic',Sdf.ValueTypeNames.Float).Set(0.)
            shader.CreateOutput('surface',Sdf.ValueTypeNames.Token)
            mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(),'surface')
            points, indices, counts = [], [], []
            for y in range(rows+1):
                for x in range(cols+1):
                    if (x+y)%2 != parity: continue
                    x0,y0 = (x-(cols+1)/2)*square,(y-(rows+1)/2)*square
                    base = len(points)
                    points.extend([(x0,y0,0),(x0+square,y0,0),(x0+square,y0+square,0),(x0,y0+square,0)])
                    counts.append(4); indices.extend(range(base,base+4))
            mesh = UsdGeom.Mesh.Define(stage,'/World/OfflineCalibrationBoard/Squares'+str(parity))
            mesh.CreatePointsAttr(points); mesh.CreateFaceVertexCountsAttr(counts); mesh.CreateFaceVertexIndicesAttr(indices)
            mesh.CreateDoubleSidedAttr(True); mesh.CreateSubdivisionSchemeAttr('none')
            UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(mat)
        # Camera ROS axes: right=-worldY, down=-worldZ, forward=worldX.
        basis = np.array([[0.,0.,1.],[-1.,0.,0.],[0.,-1.,0.]])
        cp = np.array([-1.7,0.,1.])
        rng = np.random.default_rng(181118)
        poses = []
        for i in range(a.views):
            z = (.8,1.05,1.4)[i%3]
            pitch,yaw,roll = rng.uniform(-.42,.42),rng.uniform(-.5,.5),rng.uniform(-.15,.15)
            def rx(t): return np.array([[1,0,0],[0,np.cos(t),-np.sin(t)],[0,np.sin(t),np.cos(t)]])
            def ry(t): return np.array([[np.cos(t),0,np.sin(t)],[0,1,0],[-np.sin(t),0,np.cos(t)]])
            def rz(t): return np.array([[np.cos(t),-np.sin(t),0],[np.sin(t),np.cos(t),0],[0,0,1]])
            rotation = rz(roll)@ry(yaw)@rx(pitch)
            # Diversify image coverage but keep the entire board inside view.
            u = (-.25,0,.25,0)[(i//3)%4]
            v = (-.085,.085)[(i//6)%2]
            center = np.array([u*z,v*z,z])
            poses.append({'id':f'view_{i:02d}','rotation_camera':rotation.tolist(),
                          'center_camera_m':center.tolist(),
                          'board_square_m':square,'board_inner_corners':[cols,rows]})
        a.output.mkdir(parents=True)
        lighting_cfg = load_lighting()
        captured = []
        for light in ('scene','medium'):
            cfg = {**lighting_cfg,'mode':'scene' if light == 'scene' else 'inspection'}
            evidence = apply_lighting(stage,cfg)
            dest = a.output/light
            for name in ('raw','reference'): (dest/name).mkdir(parents=True,exist_ok=True)
            (dest/'lighting.json').write_text(json.dumps(evidence,indent=2)+'\n')
            for i,pose in enumerate(poses):
                rc = np.array(pose['rotation_camera'])
                center = np.array(pose['center_camera_m'])
                rotation = basis@rc
                t = cp+basis@center
                matrix = np.eye(4); matrix[:3,:3] = rotation.T; matrix[3,:3] = t
                transform.Set(Gf.Matrix4d(matrix.tolist()))
                for _ in range(60 if i == 0 else a.warmup): world.render()
                cam.render()
                rgb = cam._uw_frame[:,:,:3].copy()
                reference = cam._rgba_annot.get_data().numpy()[:,:,:3].copy()
                depth = cam._depth_annot.get_data().numpy().copy()
                Image.fromarray(rgb).save(dest/'raw'/(pose['id']+'.png'))
                Image.fromarray(reference).save(dest/'reference'/(pose['id']+'.png'))
                np.savez_compressed(dest/(pose['id']+'.npz'),rgb=rgb,reference=reference,depth=depth)
                captured.append({'light':light,'id':pose['id']})
                print('CHECKERBOARD_CAPTURED',light,pose['id'],flush=True)
        stage.GetSessionLayer().Export(str(a.output/'calibration_session.usda'))
        meta = {'scene':str(a.scene.resolve()),'scene_sha256_before':source_hash,
                'scene_sha256_after':hashlib.sha256(a.scene.read_bytes()).hexdigest(),
                'source_sha256':{str(Path(__file__)):hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                                 str(root/'scripts/rov_lighting.py'):hashlib.sha256((root/'scripts/rov_lighting.py').read_bytes()).hexdigest()},
                'known_k':cam.get_intrinsics_matrix().tolist(),'known_d':[0.,0.,0.,0.,0.],
                'resolution':[640,360],'board_square_m':square,'board_inner_corners':[cols,rows],
                'robot_position_world_m':[-2.,0.,.9],'camera_position_world_m':cp.tolist(),
                'poses':poses,'captures':captured,
                'attenuation_rgb':list(cam._atten_coeff),'backscatter_rgb':list(cam._backscatter_coeff),
                'veiling_rgb':list(cam._backscatter_value),
                'render_settings':{k:settings.get(k) for k in ['/rtx/post/histogram/enabled','/rtx/post/tonemap/op','/rtx/post/tonemap/exposure','/rtx/rendermode']},
                'evidence_type':'Isaac RTX rendered checkerboard meshes through actual OceanSim UW_Camera, not projected/synthetic corner observations.',
                'limitations':['Ideal zero-distortion pinhole camera; no refractive camera housing.',
                               'Static session-only board, no scene source files saved or modified.',
                               'Known board pose is evaluation-only and must not drive the calibration fit.',
                               'Lighting effect measured in renderer, not physical underwater lamp radiometry.']}
        (a.output/'metadata.json').write_text(json.dumps(meta,indent=2)+'\n')
        cam.close()
        print('CAPTURE_COMPLETE',str(a.output),len(captured),flush=True)
    finally: app.close()


if __name__ == '__main__': main()
