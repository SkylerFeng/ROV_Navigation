"""OceanSim FLS + Isaac raw IMU adapter, optional sensor-only dataset capture.

Truth is written separately for offline scoring. It is never fed to localization.
"""
import json
from pathlib import Path
import numpy as np
from sensor_msgs.msg import Imu, Image
from std_msgs.msg import Header
import warp as wp


@wp.kernel
def safe_sonar_image(sonar_data: wp.array(ndim=2,dtype=wp.vec3),
                     sonar_image: wp.array(ndim=3,dtype=wp.uint8)):
    # Upstream writes width-j (out of bounds at j=0); adapter uses width-1-j.
    i,j=wp.tid()
    c=wp.uint8(sonar_data[i,j][2]*wp.float32(255))
    sonar_image[i,sonar_data.shape[1]-1-j,0]=c
    sonar_image[i,sonar_data.shape[1]-1-j,1]=c
    sonar_image[i,sonar_data.shape[1]-1-j,2]=c
    sonar_image[i,sonar_data.shape[1]-1-j,3]=wp.uint8(255)


class LocalizationSimSensors:
    def __init__(self,node,stage,output,capture=False):
        from isaacsim.sensors.physics import IMUSensor
        from isaacsim.oceansim.sensors import ImagingSonarSensor as SonarClass
        import importlib
        module=importlib.import_module('isaacsim.oceansim.sensors.ImagingSonarSensor')
        module.make_sonar_image=safe_sonar_image
        from pxr import UsdGeom
        from isaacsim.core.utils.semantics import add_update_semantics
        # Physical simulator reflectivity labels, never exported to estimator.
        for prim in stage.Traverse():
            if prim.IsA(UsdGeom.Mesh):add_update_semantics(prim,'0.5',type_label='reflectivity')
        self.imu=IMUSensor('/World/ROV/LocalizationImu',frequency=60,translation=np.zeros(3))
        self.sonar=SonarClass('/World/ROV/LocalizationSonar',translation=np.array([.32,0.,.12]),
                             min_range=.2,max_range=7.,range_res=.04,hori_fov=100.,vert_fov=15.,
                             angular_res=1.,hori_res=640)
        self.sonar.set_local_pose(translation=np.array([.32,0.,.12]),orientation=np.array([1.,0,0,0]),camera_axes='world')
        self.imu_pub=node.create_publisher(Imu,'/rov/imu_raw',50)
        self.sonar_pub=node.create_publisher(Image,'/rov/sonar/intensity',5)
        self.capture=capture;self.output=Path(output);self.index=0
        self.rng=np.random.default_rng(7301)
        self.meta={'min_range':.2,'max_range':7.,'range_res':.04,'hfov_deg':100.,
                   'vfov_deg':15.,'angular_res_deg':1.,'translation_base_m':[.32,0.,.12],
                   'type':'OceanSim 2D FLS range-azimuth intensity; elevation collapsed',
                   'imu_gyro_bias_rad_s':[.001,-.001,.002],'imu_accel_bias_m_s2':[.01,-.01,.02],
                   'imu_gyro_noise_std':.002,'imu_accel_noise_std':.02,
                   'sonar_noise':{'gau_noise_param':.2,'ray_noise_param':.02,'normalization':'all'},
                   'limitations':'No acoustic multipath or real sensor calibration; no DVL/pressure.'}
        (self.output/'localization_sensors.json').write_text(json.dumps(self.meta,indent=2))
        if capture:
            (self.output/'sensors').mkdir(exist_ok=True)
            self.imu_file=(self.output/'sensors/imu.jsonl').open('w')
            self.truth_file=(self.output/'truth.jsonl').open('w')

    def initialize(self):
        self.imu.initialize()
        self.sonar.sonar_initialize(normalizing_method='all',viewport=False,include_unlabelled=True)

    def publish_imu(self,stamp):
        frame=self.imu.get_current_frame()
        if 'lin_acc' not in frame or frame['time']<=0:return
        accel=np.asarray(frame['lin_acc'])+np.array([.01,-.01,.02])+self.rng.normal(0,.02,3)
        gyro=np.asarray(frame['ang_vel'])+np.array([.001,-.001,.002])+self.rng.normal(0,.002,3)
        msg=Imu(header=Header(stamp=stamp,frame_id='base_link'))
        msg.orientation_covariance[0]=-1. # Never use simulator orientation as an IMU estimate.
        for i,a in enumerate('xyz'):
            setattr(msg.linear_acceleration,a,float(accel[i]));setattr(msg.angular_velocity,a,float(gyro[i]))
            msg.linear_acceleration_covariance[i*4]=.02**2;msg.angular_velocity_covariance[i*4]=.002**2
        self.imu_pub.publish(msg)
        if self.capture:
            self.imu_file.write(json.dumps({'t':stamp.sec+stamp.nanosec*1e-9,'accel':accel.tolist(),'gyro':gyro.tolist()})+'\n')

    def publish_frame(self,camera,stamp,truth_pos,truth_quat):
        t=stamp.sec+stamp.nanosec*1e-9
        previous_id=self.sonar.id
        self.sonar.make_sonar_data(gau_noise_param=.2,ray_noise_param=.02)
        intensity=self.sonar.sonar_data.numpy()[:,:,2].astype(np.float32) if self.sonar.id!=previous_id else np.zeros(self.sonar.r.shape,dtype=np.float32)
        if not np.isfinite(intensity).all():intensity=np.zeros_like(intensity)
        self.sonar_pub.publish(Image(header=Header(stamp=stamp,frame_id='sonar_link'),height=intensity.shape[0],
                                     width=intensity.shape[1],encoding='32FC1',step=intensity.shape[1]*4,data=intensity.tobytes()))
        if self.capture and camera._uw_frame is not None:
            import cv2
            directory=self.output/'sensors';name=f'{self.index:06d}'
            cv2.imwrite(str(directory/(name+'.png')),camera._uw_frame[:,:,:3][:,:,::-1])
            np.savez_compressed(directory/(name+'.npz'),t=t,range=camera._degraded_depth_frame,
                                sonar=intensity,k=camera._camera_k)
            self.truth_file.write(json.dumps({'t':t,'p':list(map(float,truth_pos)),'q_wxyz':list(map(float,truth_quat))})+'\n')
            self.truth_file.flush();self.imu_file.flush()
            self.index+=1

    def close(self):
        if self.capture:self.imu_file.close();self.truth_file.close()
