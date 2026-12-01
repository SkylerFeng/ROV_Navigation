"""Replay sensor capture to localization, without opening its truth file."""
import argparse,json,time
from pathlib import Path
import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image,CameraInfo,Imu,PointCloud2,PointField
from geometry_msgs.msg import TransformStamped
from std_msgs.msg import Header
from rosgraph_msgs.msg import Clock
from tf2_ros import StaticTransformBroadcaster
from scipy.spatial.transform import Rotation
from localization_geometry import range_to_z,T_BASE_CAMERA,depth_points


def stamp(t):
    from builtin_interfaces.msg import Time
    ns=round(t*1e9);return Time(sec=ns//10**9,nanosec=ns%10**9)


def image(array,header,encoding):
    a=np.ascontiguousarray(array)
    return Image(header=header,height=a.shape[0],width=a.shape[1],encoding=encoding,step=a.strides[0],data=a.tobytes())


def main():
    p=argparse.ArgumentParser();p.add_argument('capture',type=Path);p.add_argument('--rate',type=float,default=1.)
    p.add_argument('--enhance',action='store_true');p.add_argument('--no-imu',action='store_true');p.add_argument('--degrade',choices=['none','dark','blackout','depth_noise'],default='none')
    a=p.parse_args();rclpy.init();node=Node('localization_sensor_replay')
    pubs={k:node.create_publisher(typ,topic,50 if k=='imu' else 10) for k,typ,topic in [
        ('cloud',PointCloud2,'/localization/cloud_camera'),('rgb',Image,'/localization/rgb'),('depth',Image,'/localization/depth_z'),('info',CameraInfo,'/localization/camera_info'),
        ('sonar',Image,'/rov/sonar/intensity'),('imu',Imu,'/rov/imu_raw'),('clock',Clock,'/clock')]}
    tf=TransformStamped(header=Header(frame_id='base_link'),child_frame_id='front_camera')
    q=Rotation.from_matrix(T_BASE_CAMERA[:3,:3]).as_quat()
    for i,c in enumerate('xyz'):setattr(tf.transform.translation,c,float(T_BASE_CAMERA[i,3]));setattr(tf.transform.rotation,c,float(q[i]))
    tf.transform.rotation.w=float(q[3]);static=StaticTransformBroadcaster(node);static.sendTransform(tf)
    time.sleep(3)
    imus=[json.loads(x) for x in (a.capture/'sensors/imu.jsonl').read_text().splitlines()] if not a.no_imu else []
    index=0;rng=np.random.default_rng(808)
    for filename in sorted((a.capture/'sensors').glob('*.npz')):
        started=time.monotonic();data=np.load(filename);t=float(data['t']);st=stamp(t)
        while index<len(imus) and imus[index]['t']<=t:
            v=imus[index];index+=1
            msg=Imu(header=Header(stamp=stamp(v['t']),frame_id='base_link'));msg.orientation_covariance[0]=-1.
            for i,c in enumerate('xyz'):
                setattr(msg.linear_acceleration,c,v['accel'][i]);setattr(msg.angular_velocity,c,v['gyro'][i])
                msg.linear_acceleration_covariance[i*4]=.0004;msg.angular_velocity_covariance[i*4]=.000004
            pubs['imu'].publish(msg)
        pubs['clock'].publish(Clock(clock=st))
        rgb=cv2.imread(str(filename.with_suffix('.png')))[:,:,::-1].copy();z=range_to_z(data['range'],data['k'])
        if a.enhance:
            lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB);lab[:,:,0]=cv2.createCLAHE(clipLimit=3.,tileGridSize=(8,8)).apply(lab[:,:,0]);rgb=cv2.cvtColor(lab,cv2.COLOR_LAB2RGB)
        if a.degrade=='dark':rgb=(rgb*.2).astype(np.uint8)
        if a.degrade=='blackout' and 15<t<20:rgb[:]=0;z[:]=0
        if a.degrade=='depth_noise':
            valid=z>0
            z=np.maximum(0,z+rng.normal(0,.01+.002*z*z,z.shape)).astype(np.float32)
            z[(rng.random(z.shape)<.15)|~valid]=0
        h=Header(stamp=st,frame_id='front_camera');k=data['k']
        pubs['info'].publish(CameraInfo(header=h,height=z.shape[0],width=z.shape[1],distortion_model='plumb_bob',
                         d=[0.]*5,k=k.ravel().tolist(),r=np.eye(3).ravel().tolist(),p=np.c_[k,np.zeros(3)].ravel().tolist()))
        pts=np.ascontiguousarray(depth_points(z,k,4),dtype=np.float32)
        pubs['cloud'].publish(PointCloud2(header=h,height=1,width=len(pts),fields=[PointField(name=c,offset=i*4,datatype=PointField.FLOAT32,count=1) for i,c in enumerate('xyz')],point_step=12,row_step=len(pts)*12,data=pts.tobytes(),is_dense=True))
        pubs['rgb'].publish(image(rgb,h,'rgb8'));pubs['depth'].publish(image(z,h,'32FC1'))
        pubs['sonar'].publish(image(data['sonar'],Header(stamp=st,frame_id='sonar_link'),'32FC1'))
        rclpy.spin_once(node,timeout_sec=0)
        time.sleep(max(0,.2/a.rate-(time.monotonic()-started)))
    time.sleep(2);node.destroy_node();rclpy.shutdown()

if __name__=='__main__':main()
