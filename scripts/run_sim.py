"""Isaac Sim 5.1/OceanSim navigation baseline; run with Isaac's python.sh."""
import argparse
import json
from pathlib import Path
from experiment import load_experiment

parser = argparse.ArgumentParser()
parser.add_argument("--headless", action="store_true")
parser.add_argument("--steps", type=int, default=0)
parser.add_argument("--scenario")
parser.add_argument("--scene-file", type=Path)
parser.add_argument("--output-dir")
parser.add_argument("--cloud-stride", type=int, choices=(1, 2, 4, 8), default=1)
parser.add_argument("--probe-profile", choices=("forward", "sweep", "reverse"), default="forward")
parser.add_argument("--localization-probe", action="store_true", help="Time-scripted excitation, no truth-based feedback")
parser.add_argument("--localization-sensors", action="store_true", help="Enable OceanSim FLS and raw IMU")
parser.add_argument("--record-localization", action="store_true", help="Save sensor-only RGB/range/FLS/IMU and separate truth")
parser.add_argument("--estimated-localization", action="store_true", help="Disable all navigation truth publishers; localization bridge owns odom/pose/cloud/TF")
parser.add_argument("--capture", action="store_true", help="Save overview viewport snapshots")
parser.add_argument("--record-demo", action="store_true", help="Record 5 Hz overview/RGB and read-only semantic telemetry")
parser.add_argument("--top-view", action="store_true")
parser.add_argument("--view", choices=("top", "perspective"), default="top")
parser.add_argument("--wall-time-limit", type=float, default=0)
parser.add_argument("--stop-on-blocked-goal", action="store_true")
parser.add_argument("--stop-on-goal", action="store_true")
parser.add_argument("--sim-time-limit", type=float, default=0)
parser.add_argument("--arrival-tolerance", type=float, default=None)
parser.add_argument("--settle-time", type=float, default=0)
args = parser.parse_args()
ROOT = Path(__file__).resolve().parents[1]
C = load_experiment(args.scenario)
if args.scene_file:
    C["scene_file"] = str(args.scene_file.resolve())
from datetime import datetime
from zoneinfo import ZoneInfo
run_id = C["scenario"] + "_" + datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
OUTPUT = Path(args.output_dir) if args.output_dir else ROOT / "logs/runs" / run_id
OUTPUT.mkdir(parents=True, exist_ok=True)

from isaacsim import SimulationApp
app = SimulationApp({"headless": args.headless, "width": 1280, "height": 720})
try:
    import sys
    import time
    import numpy as np
    from pxr import Gf, PhysicsSchemaTools, PhysxSchema, UsdGeom, UsdPhysics
    from hydrodynamics import Hydrodynamics, VelocityController
    from omni.physx import get_physx_simulation_interface
    from omni.physx.bindings._physx import ContactEventType
    from isaacsim.core.api import World
    from isaacsim.core.prims import SingleRigidPrim
    from isaacsim.core.utils.extensions import enable_extension
    from isaacsim.core.utils.stage import open_stage
    from isaacsim.core.utils.viewports import set_camera_view

    enable_extension("isaacsim.ros2.bridge")
    enable_extension("isaacsim.util.debug_draw")
    app.update()
    # Import only the OceanSim camera module; don't open its example UI.
    import isaacsim
    isaacsim.__path__.append("/home/ache/isaac-sim/extsUser/OceanSim/isaacsim")
    from isaacsim.oceansim.sensors.UW_Camera import UW_Camera
    import rclpy
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from nav_msgs.msg import Path as RosPath
    from rclpy.qos import QoSProfile, DurabilityPolicy
    from std_msgs.msg import String
    from viewport_paths import ViewportPaths, top_view, perspective_view
    from rosgraph_msgs.msg import Clock
    from sensor_msgs.msg import Image, PointCloud2, PointField
    from std_msgs.msg import Header
    from tf2_msgs.msg import TFMessage
    from geometry_msgs.msg import TransformStamped

    if C.get("clean_pool", False) or C["scenario"].startswith("highbay") or C.get("use_embedded_water", False):
        import carb
        # RTX defaults treat PreviewSurface opacity as a binary cutout.
        # Enable fractional opacity so the overview can see the submerged ROV.
        carb.settings.get_settings().set("/rtx/raytracing/fractionalCutoutOpacity", True)
        carb.settings.get_settings().set("/rtx/pathtracing/fractionalCutoutOpacity", True)
    open_stage(C["scene_file"])
    world = World(stage_units_in_meters=1.0, physics_dt=1/60, rendering_dt=1/30)
    stage = world.stage
    from rov_lighting import load_lighting, apply_lighting
    lighting_evidence=apply_lighting(stage,load_lighting())
    (OUTPUT/'lighting.json').write_text(json.dumps(lighting_evidence,indent=2))
    # Record the composed stage itself, independently of config names/screenshots.
    environment = stage.GetPrimAtPath("/World/Environment/Platform")
    water_prim = stage.GetPrimAtPath(C.get("water_prim", "/World/Water"))
    collider = stage.GetPrimAtPath(C["collision_prim"])
    if not collider or not collider.HasAPI(UsdPhysics.CollisionAPI):
        raise RuntimeError(f"Missing environment collider: {C['collision_prim']}")
    from pxr import Usd
    evidence = {
        "scene_file": C["scene_file"],
        "used_layers": sorted(layer.realPath for layer in stage.GetUsedLayers() if layer.realPath),
        "environment_meshes": sum(p.IsA(UsdGeom.Mesh) for p in Usd.PrimRange(environment)),
        "collision_prim": str(collider.GetPath()),
        "collision_points": len(UsdGeom.Mesh(collider).GetPointsAttr().Get()),
        "water_meshes": sum(p.IsA(UsdGeom.Mesh) for p in Usd.PrimRange(water_prim)),
        "water_has_colliders": any(p.HasAPI(UsdPhysics.CollisionAPI) for p in Usd.PrimRange(water_prim)),
        "water_boundary": json.loads((ROOT / C["water_boundary"]).read_text()),
        "water_surface": C["water_surface"], "pool_floor": C["pool_floor"],
        "water_model": "configured finite region with reduced-order fluid forces; not CFD or measured water geometry",
        "environment_geometry": "engineered Tile3 footprint pool" if C.get("clean_pool") else "referenced scan",
    }
    (OUTPUT / "scene_evidence.json").write_text(json.dumps(evidence, indent=2))
    if C.get("render_pool_collision", False):
        from build_scene import reveal_pool_collision
        reveal_pool_collision(stage, C["collision_prim"])
    from build_scene import translate
    translate(stage.GetPrimAtPath("/World/Markers/Goal"), [*C["goal"][:2], C["water_surface"]+.1])
    translate(stage.GetPrimAtPath("/World/Markers/Start"), [*C["start"][:2], C["water_surface"]+.1])
    body = stage.GetPrimAtPath("/World/ROV")
    physics_mode = C.get("physics_mode", "legacy")
    if physics_mode not in ("legacy", "hydrodynamics"):
        raise ValueError(f"Unknown physics_mode: {physics_mode}")
    dynamics = servo = None
    api = PhysxSchema.PhysxRigidBodyAPI.Apply(body)
    if physics_mode == "hydrodynamics":
        boundary = json.loads((ROOT / C["water_boundary"]).read_text())
        dynamics = Hydrodynamics(C.get("hydrodynamics", {}), C["water_surface"], C["pool_floor"], boundary)
        servo = VelocityController(C.get("hydrodynamics", {}))
        # PhysX applies weight; our model applies buoyancy and fluid forces.
        # Disable built-in damping to avoid applying drag twice.
        # Camera initialization advances Kit; activate gravity only once the
        # fluid callback is ready, so setup cannot drop the ROV onto the floor.
        api.CreateDisableGravityAttr(True)
        api.CreateLinearDampingAttr(0.0)
        api.CreateAngularDampingAttr(0.0)
        api.CreateEnableGyroscopicForcesAttr(True)
        physics = UsdPhysics.Scene(stage.GetPrimAtPath("/World/PhysicsScene"))
        physics.CreateGravityDirectionAttr(Gf.Vec3f(0, 0, -1))
        physics.CreateGravityMagnitudeAttr(dynamics.p["gravity_m_s2"])
        mass = UsdPhysics.MassAPI.Apply(body)
        mass.CreateMassAttr(dynamics.p["mass_kg"])
        mass.CreateCenterOfMassAttr(Gf.Vec3f(*map(float, dynamics.p["center_of_mass_body_m"])))
        mass.CreateDiagonalInertiaAttr(Gf.Vec3f(*map(float, dynamics.p["inertia_kg_m2"])))
        mass.CreatePrincipalAxesAttr(Gf.Quatf(1.0, Gf.Vec3f(0)))
    else:
        api.CreateDisableGravityAttr(True)
        api.CreateLinearDampingAttr(2.0)
        api.CreateAngularDampingAttr(4.0)
    forces = PhysxSchema.PhysxForceAPI.Apply(body)
    forces.CreateForceEnabledAttr(True)
    forces.CreateWorldFrameEnabledAttr(True)
    forces.CreateModeAttr("force")
    forces.CreateForceAttr(Gf.Vec3f(0))
    forces.CreateTorqueAttr(Gf.Vec3f(0))
    PhysxSchema.PhysxContactReportAPI.Apply(body).CreateThresholdAttr().Set(0)
    contacts = {}
    def on_contacts(headers, data):
        for header in headers:
            if header.type == ContactEventType.CONTACT_LOST:
                continue
            pair = sorted(str(PhysicsSchemaTools.intToSdfPath(v)) for v in (header.collider0, header.collider1))
            if not any(path.startswith("/World/ROV/") for path in pair):
                continue
            key = " | ".join(pair)
            now = float(world.current_time)
            entry = contacts.setdefault(key, {"colliders": pair, "first_time": now, "reports": 0})
            entry["last_time"] = now
            entry["reports"] += 1
            if header.num_contact_data:
                contact = data[header.contact_data_offset]
                entry["last_contact_position"] = list(map(float, contact.position))
                entry["last_contact_normal"] = list(map(float, contact.normal))
                entry["last_contact_impulse"] = list(map(float, contact.impulse))
                separations = [float(data[i].separation) for i in range(header.contact_data_offset, header.contact_data_offset+header.num_contact_data)]
                entry["min_separation_m"] = min(entry.get("min_separation_m", float("inf")), min(separations))
                entry["max_separation_m"] = max(entry.get("max_separation_m", -float("inf")), max(separations))
                if min(separations) < 0:
                    entry["penetration_reports"] = entry.get("penetration_reports", 0)+1
                impulses = [float(np.linalg.norm(data[i].impulse)) for i in range(header.contact_data_offset, header.contact_data_offset+header.num_contact_data)]
                impulse = max(impulses, default=0)
                entry["max_impulse_norm"] = max(entry.get("max_impulse_norm", 0), impulse)
                if impulse > 1e-6:
                    entry["nonzero_impulse_reports"] = entry.get("nonzero_impulse_reports", 0)+1
                    entry.setdefault("first_impulse_time", now)
                    entry["last_impulse_time"] = now
    contact_subscription = get_physx_simulation_interface().subscribe_contact_report_events(on_contacts)
    robot = world.scene.add(SingleRigidPrim("/World/ROV", name="rov", position=np.array(C["start"])))
    robot.set_default_state(position=np.array(C["start"]), orientation=np.array([1.0, 0, 0, 0]))
    camera = UW_Camera("/World/ROV/FrontCamera", resolution=C["camera_resolution"],
                       translation=np.array([0.3, 0.0, 0.1]))
    world.reset()
    camera.set_local_pose(translation=np.array([0.3, 0, 0.1]),
                          orientation=np.array([1.0, 0, 0, 0]), camera_axes="world")
    # Explicit simulated camera coverage; use matching aperture/focal units.
    hfov = np.radians(C.get("camera_horizontal_fov_deg", 53.03184))
    camera.set_focal_length(camera.get_horizontal_aperture()/(2*np.tan(hfov/2)))
    camera.set_clipping_range(0.08, 15.0)
    camera.initialize(viewport=False, max_range=8.0)
    camera._camera_k = camera.get_intrinsics_matrix()
    (OUTPUT / "camera_calibration.json").write_text(json.dumps({
        "intrinsics": np.asarray(camera._camera_k).tolist(), "resolution": C["camera_resolution"],
        "horizontal_fov_deg": float(np.degrees(2*np.arctan(C["camera_resolution"][0]/(2*camera._camera_k[0,0]))))}, indent=2))
    set_camera_view(eye=np.array([0, -6, 5]), target=np.array([0, 0, 1]))
    if args.top_view or args.view == "top":
        top_view(C)
    elif C.get('overview_eye'):
        perspective_view(C)
    rclpy.init()
    node = rclpy.create_node("rov_oceansim")
    odom_pub = node.create_publisher(Odometry, "/evaluation/truth/odom" if args.estimated_localization else "/rov/odom", 10)
    cloud_pub = node.create_publisher(PointCloud2, "/rov/cloud_world", 10)
    rgb_pub = node.create_publisher(Image, "/rov/rgb", 10)
    from semantic_sensors import SemanticSensors
    semantic_sensors = SemanticSensors(node, publish_truth=not args.estimated_localization)
    localization_sensors = None
    if args.localization_sensors or args.record_localization:
        from localization_sim_sensors import LocalizationSimSensors
        localization_sensors = LocalizationSimSensors(node, stage, OUTPUT, args.record_localization)
        world.reset()  # New Isaac IMU must exist before physics initialization.
        localization_sensors.initialize()
    clock_pub = node.create_publisher(Clock, "/clock", 10)
    tf_pub = node.create_publisher(TFMessage, "/tf", 10)
    command = {"linear": np.zeros(3), "yaw_rate": 0.0, "received": -float("inf")}

    def receive(msg):
        command["linear"] = np.array([msg.linear.x, msg.linear.y, msg.linear.z])
        command["yaw_rate"] = msg.angular.z
        command["received"] = time.monotonic()

    node.create_subscription(Twist, "/rov/cmd_vel_world", receive, 10)
    visualization = ViewportPaths(C)
    visualization.window.visible = not args.headless
    path_qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    node.create_subscription(RosPath, "/rov/planned_path", visualization.receive_path, path_qos)
    node.create_subscription(RosPath, "/rov/control_polygon", visualization.receive_controls, path_qos)
    node.create_subscription(String, "/rov/plan_info", lambda msg: setattr(visualization, "info", json.loads(msg.data)), path_qos)
    history = []
    samples = []
    controls = []
    telemetry = {"tracking": None, "planner": None}
    def receive_status(kind, msg):
        data = json.loads(msg.data)
        telemetry[kind] = data
        setattr(visualization, kind+"_status", data)
    node.create_subscription(String, "/rov/tracking_status", lambda msg: receive_status("tracking", msg), 10)
    node.create_subscription(String, "/rov/planner_status", lambda msg: receive_status("planner", msg), 10)
    semantic_result = {"state": None}
    def receive_semantic_status(msg):
        try:
            semantic_result.update(json.loads(msg.data))
        except ValueError:
            pass
    if C["scenario"] == "platform_semantic":
        node.create_subscription(String, "/rov/semantic/status", receive_semantic_status, 10)
    demo_recorder = None
    if args.record_demo:
        from semantic_demo_capture import DemoCapture
        demo_recorder = DemoCapture(OUTPUT / 'demo', world, C)
        node.create_subscription(String, '/rov/semantic/debug', demo_recorder.receive_debug, 1)
    arrival_since = None
    blocked_since = None
    arrival_tolerance = args.arrival_tolerance if args.arrival_tolerance is not None else C.get("goal_tolerance", .3)
    points = np.empty((0, 3), dtype=np.float32)
    step = 0
    pos, quat = robot.get_world_pose()
    loop_started = time.monotonic()
    stop_reason = "step_limit"
    hydro_input = {"velocity": np.zeros(3), "yaw_rate": 0.0}
    hydro_output = {"force": np.zeros(3), "torque": np.zeros(3), "details": None}
    if dynamics is not None:
        def apply_fluid_forces(dt):
            # One rendered frame may advance multiple physics steps. Evolve the
            # servo and actuator states on the physics clock, not frame count.
            body_pos, body_quat = robot.get_world_pose()
            body_velocity = robot.get_linear_velocity()
            body_angular = robot.get_angular_velocity()
            force_cmd, torque_cmd = servo.step(dt, body_quat, body_velocity, body_angular,
                                              hydro_input["velocity"], hydro_input["yaw_rate"])
            fluid_force, fluid_torque, details = dynamics.step(
                dt, body_pos, body_quat, body_velocity, body_angular, force_cmd, torque_cmd)
            forces.GetForceAttr().Set(Gf.Vec3f(*map(float, fluid_force)))
            forces.GetTorqueAttr().Set(Gf.Vec3f(*map(float, fluid_torque)))
            hydro_output.update(force=fluid_force, torque=fluid_torque, details=details)
        world.add_physics_callback("rov_fluid_forces", apply_fluid_forces)
        api.GetDisableGravityAttr().Set(False)
    node.get_logger().info("ROV ready. World velocities: /rov/cmd_vel_world; start planner separately.")
    while app.is_running() and (not args.steps or step < args.steps):
        if semantic_result.get("state") in ("SUCCEEDED", "FAILED"):
            stop_reason = "semantic_" + semantic_result["state"].lower()
            break
        if args.wall_time_limit and time.monotonic()-loop_started > args.wall_time_limit:
            stop_reason = "wall_time_limit"
            break
        blocked = telemetry["planner"] and telemetry["planner"].get("state") == "BLOCKED_GOAL"
        blocked_since = (world.current_time if blocked_since is None else blocked_since) if blocked else None
        if args.stop_on_blocked_goal and blocked_since is not None and world.current_time-blocked_since > 1 and np.linalg.norm(robot.get_linear_velocity()) < .02:
            stop_reason = "goal_occupied"
            break
        if args.sim_time_limit and world.current_time >= args.sim_time_limit:
            stop_reason = "simulation_time_limit"
            break
        inside_goal = step > 60 and np.linalg.norm(pos-np.array(C["goal"])) < arrival_tolerance
        arrival_since = (world.current_time if arrival_since is None else arrival_since) if inside_goal else None
        if args.stop_on_goal and arrival_since is not None and world.current_time-arrival_since >= args.settle_time:
            stop_reason = "goal_reached"
            break
        for _ in range(4):
            rclpy.spin_once(node, timeout_sec=0)
        if not world.is_playing():
            world.step(render=True)
            continue
        pos, quat = robot.get_world_pose()
        velocity = robot.get_linear_velocity()
        angular = robot.get_angular_velocity()
        fresh = time.monotonic() - command["received"] <= C["command_timeout"]
        desired = command["linear"].copy() if fresh else np.zeros(3)
        if args.localization_probe:
            probe_t=float(world.current_time)
            desired=np.array([.08,0.,0.]) if 5<probe_t<22 else (np.array([.05,.03,0.]) if 28<probe_t<40 else np.zeros(3))
            command["yaw_rate"] = .08 if 22<probe_t<28 else 0.
            if args.probe_profile=='sweep':
                desired=np.array([.04,-.025,0.]) if 5<probe_t<28 else np.zeros(3)
                command["yaw_rate"] = -.06 if 12<probe_t<22 else (.06 if 25<probe_t<35 else 0.)
            elif args.probe_profile=='reverse':
                desired=np.array([-.035,-.02,0.]) if 5<probe_t<25 else (np.array([.04,.01,0.]) if 30<probe_t<50 else np.zeros(3))
                command["yaw_rate"] = .04 if 10<probe_t<20 else (-.04 if 30<probe_t<40 else 0.)
            fresh=True
        if not np.all(np.isfinite(desired)):
            desired[:] = 0
        speed = np.linalg.norm(desired)
        if speed > C["max_velocity"]:
            desired *= C["max_velocity"] / speed
        # Bound vertical motion to keep the full hull submerged and above floor.
        if pos[2] < 0.88:
            desired[2] = max(desired[2], 0.08)
        if pos[2] > 1.18:
            desired[2] = min(desired[2], -0.08)
        yaw_rate = float(np.clip(command["yaw_rate"], -0.5, 0.5)) if fresh else 0.0
        if not np.isfinite(yaw_rate):
            yaw_rate = 0.0
        hydro = None
        if dynamics is not None:
            hydro_input.update(velocity=desired, yaw_rate=yaw_rate)
        else:
            # Historical neutral-buoyancy approximation for controlled comparisons.
            force = np.clip(5.0 * (6.0 * (desired - velocity) + 2.0 * velocity), -12, 12)
            q = Gf.Quatd(float(quat[0]), Gf.Vec3d(*map(float, quat[1:])))
            up = np.array(Gf.Rotation(q).TransformDir(Gf.Vec3d(0, 0, 1)))
            torque = 2 * np.cross(up, [0, 0, 1]) - 0.5 * angular
            torque[2] = 0.4 * (yaw_rate - angular[2])
            forces.GetForceAttr().Set(Gf.Vec3f(*map(float, force)))
            forces.GetTorqueAttr().Set(Gf.Vec3f(*map(float, torque)))
        world.step(render=True)
        if dynamics is not None:
            force, torque, hydro = hydro_output["force"], hydro_output["torque"], hydro_output["details"]
        step += 1
        stamp = Clock()
        t = world.current_time
        stamp.clock.sec = int(t)
        stamp.clock.nanosec = int((t % 1) * 1e9)
        clock_pub.publish(stamp)
        pos, quat = robot.get_world_pose()
        odom = Odometry()
        odom.header = Header(stamp=stamp.clock, frame_id="world")
        odom.child_frame_id = "base_link"
        odom.pose.pose.position.x, odom.pose.pose.position.y, odom.pose.pose.position.z = map(float, pos)
        odom.pose.pose.orientation.w, odom.pose.pose.orientation.x, odom.pose.pose.orientation.y, odom.pose.pose.orientation.z = map(float, quat)
        # EGO's odometry callback expects world-frame linear velocity.
        odom.twist.twist.linear.x, odom.twist.twist.linear.y, odom.twist.twist.linear.z = map(float, robot.get_linear_velocity())
        odom_pub.publish(odom)
        tf = TransformStamped(header=odom.header, child_frame_id="base_link")
        tf.transform.translation.x, tf.transform.translation.y, tf.transform.translation.z = map(float, pos)
        tf.transform.rotation = odom.pose.pose.orientation
        if not args.estimated_localization:
            tf_pub.publish(TFMessage(transforms=[tf]))
        if localization_sensors:
            localization_sensors.publish_imu(stamp.clock)
        if step % 300 == 0:
            progress = {"simulation_seconds": float(t), "position": pos.tolist(),
                        "goal_distance": float(np.linalg.norm(pos-np.array(C["goal"]))),
                        "contacts": list(contacts.values()), "desired_velocity": desired.tolist(), "force": force.tolist()}
            (OUTPUT / "progress.json").write_text(json.dumps(progress, indent=2))
            print("Progress", json.dumps(progress), flush=True)
        if step % 6 == 0:
            samples.append([float(t), *map(float, pos)])
            controls.append({"t": float(t), "desired_velocity": desired.tolist(), "force": force.tolist(),
                             "velocity": robot.get_linear_velocity().tolist(), "orientation": quat.tolist(),
                             "angular_velocity": robot.get_angular_velocity().tolist(),
                             "torque": torque.tolist(), "physics_mode": physics_mode,
                             "hydrodynamics": hydro, "fresh_command": fresh, **telemetry})
            camera.render()
            # Establish the planner/controller baseline before testing optical
            # depth dropout. OceanSim RGB remains underwater-rendered.
            if C.get("depth_mode", "ideal") == "ideal":
                raw_depth = camera._depth_annot.get_data().numpy()
                camera._degraded_depth_frame = np.where(
                    np.isfinite(raw_depth) & (raw_depth > 0.08) & (raw_depth < 8.0),
                    raw_depth, 0.0).astype(np.float32)
            semantic_sensors.publish(camera, stamp.clock)
            if localization_sensors:
                localization_sensors.publish_frame(camera, stamp.clock, pos, quat)
            points = camera._build_pointcloud(stride=args.cloud_stride)
            if len(points) and not args.estimated_localization:
                cp, cq = camera.get_world_pose(camera_axes="ros")
                rotation = Gf.Rotation(Gf.Quatd(float(cq[0]), Gf.Vec3d(*map(float, cq[1:]))))
                matrix = np.array([rotation.TransformDir(Gf.Vec3d(*axis)) for axis in np.eye(3)])
                points = np.ascontiguousarray(points @ matrix + cp, dtype=np.float32)
                cloud = PointCloud2(header=odom.header, height=1, width=len(points),
                    fields=[PointField(name=n, offset=i*4, datatype=PointField.FLOAT32, count=1) for i, n in enumerate("xyz")],
                    is_bigendian=False, point_step=12, row_step=len(points)*12,
                    data=points.tobytes(), is_dense=True)
                cloud_pub.publish(cloud)
            if camera._uw_frame is not None:
                rgb = np.ascontiguousarray(camera._uw_frame[:, :, :3], dtype=np.uint8)
                rgb_pub.publish(Image(header=Header(stamp=stamp.clock, frame_id="front_camera"),
                    height=rgb.shape[0], width=rgb.shape[1], encoding="rgb8", step=rgb.shape[1]*3, data=rgb.tobytes()))
            history.append(tuple(map(float, pos)))
            history = history[-2000:]
            visualization.update(history, pos)
            if demo_recorder is not None:
                demo_recorder.capture(float(t), camera._uw_frame, pos, quat)
            # Debug overlays are viewport-only, not part of the sensor scene.
            if args.capture and step in (120, 600, 1800, 3600):
                from omni.kit.viewport.utility import capture_viewport_to_file, get_active_viewport
                capture_viewport_to_file(get_active_viewport(), str(OUTPUT / f"viewport_{step}.png"))
    if demo_recorder is not None:
        demo_recorder.close()
    if localization_sensors:localization_sensors.close()
    if not samples:
        samples.append([float(world.current_time), *map(float, pos)])
    result = {
        "steps": step, "samples": samples,
        "simulation_seconds": float(world.current_time), "wall_seconds": time.monotonic()-loop_started,
        "pool_collision_visibility": str(UsdGeom.Imageable(stage.GetPrimAtPath(C["collision_prim"])).ComputeVisibility()),
        "cloud_stride": args.cloud_stride,
        "arrival_tolerance": arrival_tolerance, "settle_time": args.settle_time,
        "sim_time_limit": args.sim_time_limit, "wall_time_limit": args.wall_time_limit,
        "contacts": list(contacts.values()),
        "final_position": list(map(float, pos)),
        "goal_distance": float(np.linalg.norm(pos - np.array(C["goal"]))),
        "cloud_frames": camera._id,
        "depth_mode": C.get("depth_mode", "ideal"),
        "physics_mode": physics_mode,
        "semantic_result": semantic_result,
        "scenario": C["scenario"], "config": C, "plan_updates": visualization.updates,
        "output_dir": str(OUTPUT), "stop_reason": stop_reason,
    }
    (ROOT / "logs/last_run.json").write_text(json.dumps(result, indent=2))
    (OUTPUT / "run.json").write_text(json.dumps(result, indent=2))
    (OUTPUT / "controls.json").write_text(json.dumps(controls))
    (OUTPUT / "plans.json").write_text(json.dumps(list(visualization.journal)))
    if camera._uw_frame is not None:
        np.save(ROOT / "logs/last_camera.npy", camera._uw_frame)
        np.save(OUTPUT / "camera.npy", camera._uw_frame)
    if len(points):
        np.save(ROOT / "logs/last_cloud.npy", points)
    print("Simulation completed", step, "steps; goal distance", np.linalg.norm(pos - C["goal"]), flush=True)
    camera.close()
    node.destroy_node()
    rclpy.shutdown()
except BaseException:
    import traceback
    traceback.print_exc()
    raise
finally:
    app.close()
