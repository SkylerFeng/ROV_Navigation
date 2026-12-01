"""Set IMU's unobservable initial yaw to zero; retain gravity roll/pitch.

No magnetometer, so this is an odom gauge, NOT absolute compass heading.
"""
import numpy as np
import rclpy
from sensor_msgs.msg import Imu
from scipy.spatial.transform import Rotation


def main():
    rclpy.init();node=rclpy.create_node('rov_imu_yaw_gauge');first=[None]
    pub=node.create_publisher(Imu,'/rov/imu',100)
    def callback(msg):
        q=msg.orientation
        if msg.orientation_covariance[0]<0:return
        r=Rotation.from_quat([q.x,q.y,q.z,q.w])
        if first[0] is None:
            m=r.as_matrix();first[0]=Rotation.from_euler('z',-np.arctan2(m[1,0],m[0,0]))
        values=(first[0]*r).as_quat()
        for i,c in enumerate('xyzw'):setattr(msg.orientation,c,float(values[i]))
        pub.publish(msg)
    node.create_subscription(Imu,'/rov/imu_attitude',callback,100)
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:
        node.destroy_node()
        if rclpy.ok():rclpy.shutdown()

if __name__=='__main__':main()
