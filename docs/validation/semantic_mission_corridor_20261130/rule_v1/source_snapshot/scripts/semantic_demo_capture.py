"""Optional read-only Isaac recording; no commands, semantic truth or image changes.

Overview is a presentation camera. Its asynchronous viewport capture is requested
at the recorded sim time, then delivered on a later render frame. RGB has the
exact sensor timestamp. Never use the overview as perception/audit evidence.
"""
import gzip
import json
from collections import deque

import numpy as np


class DemoCapture:
    def __init__(self, output, world, config):
        from pxr import UsdGeom
        from isaacsim.core.utils.viewports import set_camera_view
        from omni.kit.viewport.utility import get_active_viewport
        self.output = output
        self.world = world
        for name in ('overview', 'rgb'):
            (output / name).mkdir(parents=True, exist_ok=False)
        self.frames = (output / 'frames.jsonl').open('w')
        self.telemetry = gzip.open(output / 'debug.jsonl.gz', 'wt')
        self.viewport = get_active_viewport()
        self.viewport.resolution = (1280, 720)
        camera = UsdGeom.Camera.Define(world.stage, '/OmniverseKit_Persp')
        self.viewport.camera_path = '/OmniverseKit_Persp'
        view=world.stage.GetRootLayer().customLayerData
        center=list(view.get('demoOverviewCenter', [-1., -.25]))
        width=float(view.get('demoOverviewWidth',6.5))
        camera.CreateProjectionAttr('orthographic')
        camera.CreateHorizontalApertureAttr(width*10)
        camera.CreateVerticalApertureAttr(width*10*720/1280)
        set_camera_view(eye=np.array([*center, 2.8]),
                        target=np.array([center[0],center[1]+.0001,config['water_surface']]),
                        camera_prim_path='/OmniverseKit_Persp')
        self.pending = deque(maxlen=16)
        self.index = 0
        metadata = {'overview_resolution': [1280, 720], 'overview_center_xy_m': center,
                    'overview_width_m': width, 'nominal_sim_interval_s': .2,
                    'rgb': 'Unmodified OceanSim underwater sensor RGB; timestamp is exact.',
                    'overview': 'Asynchronous next-render viewport capture; timestamp is request time, not exact exposure.',
                    'debug': 'Read-only /rov/semantic/debug; same-frame detections with their own camera.sim_time.',
                    'scope': 'Presentation-only; no navigation, sensor, light or physics parameters modified.'}
        (output / 'capture.json').write_text(json.dumps(metadata, indent=2) + '\n')

    def receive_debug(self, msg):
        self.telemetry.write(msg.data + '\n')
        self.telemetry.flush()

    def capture(self, sim_time, rgb, position, orientation):
        from PIL import Image
        from omni.kit.viewport.utility import capture_viewport_to_file
        if rgb is None:
            return
        name = f'{self.index:06d}'
        Image.fromarray(np.asarray(rgb[:, :, :3], dtype=np.uint8)).save(
            self.output / 'rgb' / (name + '.jpg'), quality=95)
        self.pending.append(capture_viewport_to_file(
            self.viewport, str(self.output / 'overview' / (name + '.png'))))
        self.frames.write(json.dumps({'index': self.index, 'sim_time': sim_time,
            'position': list(map(float, position)), 'orientation': list(map(float, orientation)),
            'overview': 'overview/' + name + '.png', 'rgb': 'rgb/' + name + '.jpg'}) + '\n')
        self.frames.flush()
        self.index += 1

    def close(self):
        # Flush pending viewport work without advancing the physics clock.
        import omni.kit.renderer_capture
        for _ in range(5):
            self.world.render()
        omni.kit.renderer_capture.acquire_renderer_capture_interface().wait_async_capture()
        self.frames.close()
        self.telemetry.close()
