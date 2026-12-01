"""Publish navigation inputs from estimated pose only, with quality gating.

Sensor topics have no pose truth. World/map initialization must be calibrated
externally. Map jumps stop output; local odom remains on its own TF branch.
"""
import argparse,json
from pathlib import Path
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from nav_msgs.msg import Odometry
from geometry_msgs.msg import PoseStamped
from sensor_msgs.msg import Image,CameraInfo,PointCloud2,PointField
from std_msgs.msg import String,Header
from tf2_ros import Buffer,TransformListener,StaticTransformBroadcaster
from geometry_msgs.msg import TransformStamped
from scipy.spatial.transform import Rotation
from localization_geometry import range_to_z,depth_points,transform_points,pose_matrix,T_BASE_CAMERA
from localization_guard import PoseGuard


class Bridge(Node):
    def __init__(self,initial,config_path=None):
        super().__init__('rov_localization_bridge')
        cfg=json.loads((Path(config_path) if config_path else Path(__file__).resolve().parents[1]/'config/localization/depth_icp.json').read_text())
        self.guard=PoseGuard(cfg['guard']);self.cfg=cfg['guard'];self.initial=initial
        self.buffer=Buffer();self.listener=TransformListener(self.buffer,self)
        self.previous=None;self.last_map=None;self.k=None;self.last_good=-float('inf');self.last_receipt=-float('inf');self.raw_t=-float('inf');self.pending={};self.fault=None
        self.local_cloud=self.create_publisher(PointCloud2,'/localization/cloud_camera',10)
        self.rgb=self.create_publisher(Image,'/localization/rgb',10)
        self.depth=self.create_publisher(Image,'/localization/depth_z',10)
        self.info=self.create_publisher(CameraInfo,'/localization/camera_info',10)
        self.pose=self.create_publisher(PoseStamped,'/rov/camera_pose',10)
        self.odom=self.create_publisher(Odometry,'/rov/odom',10)
        self.cloud=self.create_publisher(PointCloud2,'/rov/cloud_world',10)
        self.status=self.create_publisher(String,'/localization/status',10)
        self.create_subscription(CameraInfo,'/rov/camera_info',self.camera_info,qos_profile_sensor_data)
        self.create_subscription(Image,'/rov/depth_range',self.depth_input,qos_profile_sensor_data)
        self.create_subscription(Image,'/rov/rgb',self.rgb_input,qos_profile_sensor_data)
        self.create_subscription(Odometry,'/localization/odom_raw',self.odometry,30)
        self.create_timer(.1,self.watchdog)
        tf=TransformStamped(header=Header(frame_id='base_link'),child_frame_id='front_camera')
        q=Rotation.from_matrix(T_BASE_CAMERA[:3,:3]).as_quat()
        for i,c in enumerate('xyz'):setattr(tf.transform.translation,c,float(T_BASE_CAMERA[i,3]));setattr(tf.transform.rotation,c,float(q[i]))
        tf.transform.rotation.w=float(q[3]);self.static=StaticTransformBroadcaster(self)
        world_map=TransformStamped(header=Header(frame_id='world'),child_frame_id='map')
        initial_q=Rotation.from_matrix(self.initial[:3,:3]).as_quat()
        for i,c in enumerate('xyz'):setattr(world_map.transform.translation,c,float(self.initial[i,3]))
        for i,c in enumerate('xyzw'):setattr(world_map.transform.rotation,c,float(initial_q[i]))
        self.static.sendTransform([world_map,tf])

    def report(self,t,state):
        self.status.publish(String(data=json.dumps({'t':t,'state':state,'source':'RTAB-Map sensor odometry + IMU','truth_inputs':False})))

    def watchdog(self):
        now=self.get_clock().now().nanoseconds/1e9
        if now-self.last_good>self.cfg['stale_s'] and now-self.last_receipt>self.cfg['stale_s']:
            if np.isfinite(self.last_good):self.fault=self.fault or 'STALE_STOP_RESTART_REQUIRED'
            self.report(now,self.fault or 'WAIT_INITIALIZATION')

    def camera_info(self,msg):
        self.k=np.array(msg.k).reshape(3,3);self.info.publish(msg)

    def rgb_input(self,msg):
        import cv2
        if msg.encoding!='rgb8':return
        rgb=np.frombuffer(msg.data,np.uint8).reshape(msg.height,msg.step)[:,:msg.width*3].reshape(msg.height,msg.width,3)
        lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB);lab[:,:,0]=cv2.createCLAHE(3.,(8,8)).apply(lab[:,:,0])
        enhanced=np.ascontiguousarray(cv2.cvtColor(lab,cv2.COLOR_LAB2RGB));msg.data=enhanced.tobytes();msg.step=msg.width*3
        self.rgb.publish(msg)

    def depth_input(self,msg):
        if self.k is None or msg.encoding!='32FC1' or msg.is_bigendian:return
        d=np.frombuffer(msg.data,dtype=np.float32).reshape(msg.height,msg.step//4)[:,:msg.width]
        z=range_to_z(d,self.k);msg.data=z.tobytes();msg.step=msg.width*4;self.depth.publish(msg)
        pts=np.ascontiguousarray(depth_points(z,self.k,4),dtype=np.float32)
        self.local_cloud.publish(PointCloud2(header=msg.header,height=1,width=len(pts),fields=[PointField(name=c,offset=i*4,datatype=PointField.FLOAT32,count=1) for i,c in enumerate('xyz')],point_step=12,row_step=len(pts)*12,data=pts.tobytes(),is_dense=True))
        t=msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9
        self.pending[round(t,6)]=(msg.header,z,self.k.copy())
        self.pending={key:value for key,value in self.pending.items() if t-key<2.}

    def publish_geometry(self,t,world):
        item=self.pending.pop(round(t,6),None)
        if item is None:return
        header,z,k=item;camera=world@T_BASE_CAMERA
        pose=PoseStamped(header=Header(stamp=header.stamp,frame_id='world'))
        for i,c in enumerate('xyz'):setattr(pose.pose.position,c,float(camera[i,3]))
        q=Rotation.from_matrix(camera[:3,:3]).as_quat()
        for i,c in enumerate('xyzw'):setattr(pose.pose.orientation,c,float(q[i]))
        self.pose.publish(pose)
        points=np.ascontiguousarray(transform_points(depth_points(z,k),camera),dtype=np.float32)
        self.cloud.publish(PointCloud2(header=pose.header,height=1,width=len(points),
            fields=[PointField(name=c,offset=i*4,datatype=PointField.FLOAT32,count=1) for i,c in enumerate('xyz')],
            point_step=12,row_step=len(points)*12,data=points.tobytes(),is_dense=True))

    def odometry(self,msg):
        t=msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9
        if self.fault:self.report(t,self.fault);return
        if np.isfinite(self.last_good) and t-self.last_good>self.cfg['stale_s']:
            self.fault='STALE_STOP_RESTART_REQUIRED';self.report(t,self.fault);return
        p=msg.pose.pose.position;q=msg.pose.pose.orientation
        local=pose_matrix([p.x,p.y,p.z],[q.x,q.y,q.z,q.w]);good,reason=self.guard.check(t,local,msg.pose.covariance)
        if not good:self.report(t,reason);return
        try:tf=self.buffer.lookup_transform('map','odom',rclpy.time.Time())
        except Exception:self.report(t,'WAIT_MAP_TF');return
        p=tf.transform.translation;q=tf.transform.rotation;map_odom=pose_matrix([p.x,p.y,p.z],[q.x,q.y,q.z,q.w])
        if self.last_map is not None:
            delta=np.linalg.inv(self.last_map)@map_odom
            if np.linalg.norm(delta[:3,3])>self.cfg['max_map_jump_m'] or Rotation.from_matrix(delta[:3,:3]).magnitude()>self.cfg['max_map_jump_rad']:
                self.fault='MAP_JUMP_STOP';self.report(t,self.fault);return
        if t-(tf.header.stamp.sec+tf.header.stamp.nanosec*1e-9)>1.0:self.report(t,'STALE_MAP_TF');return
        self.last_map=map_odom;world=self.initial@map_odom@local
        # Existing EGO/tracker consumes world-frame velocity, unlike standard Odometry.
        velocity=np.zeros(3)
        if self.previous is not None:
            pt,previous_local=self.previous
            if 0<t-pt<.5:velocity=(self.initial@map_odom)[:3,:3]@(local[:3,3]-previous_local[:3,3])/(t-pt)
        self.previous=(t,local);self.last_good=t;self.last_receipt=self.get_clock().now().nanoseconds/1e9
        r6=np.zeros((6,6));r6[:3,:3]=(self.initial@map_odom)[:3,:3];r6[3:,3:]=r6[:3,:3]
        msg.pose.covariance=(r6@np.asarray(msg.pose.covariance).reshape(6,6)@r6.T).ravel().tolist()
        msg.header.frame_id='world';p=world[:3,3];q=Rotation.from_matrix(world[:3,:3]).as_quat()
        for i,c in enumerate('xyz'):setattr(msg.pose.pose.position,c,float(p[i]));setattr(msg.twist.twist.linear,c,float(velocity[i]))
        for i,c in enumerate('xyzw'):setattr(msg.pose.pose.orientation,c,float(q[i]))
        self.odom.publish(msg);self.publish_geometry(t,world);self.report(t,'TRACKING')


def main():
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path);p.add_argument('--world-from-map',nargs=6,type=float,default=[0]*6,metavar=('X','Y','Z','ROLL','PITCH','YAW'))
    a,ros=p.parse_known_args();rclpy.init(args=ros);t=np.eye(4);t[:3,3]=a.world_from_map[:3];t[:3,:3]=Rotation.from_euler('xyz',a.world_from_map[3:]).as_matrix()
    node=Bridge(t,a.config)
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:
        node.destroy_node()
        if rclpy.ok():rclpy.shutdown()

if __name__=='__main__':main()
