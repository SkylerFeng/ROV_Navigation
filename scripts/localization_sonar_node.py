"""FLS planar matching alongside RGB-D. Experimental constraint, disabled by default.

Publishes quality diagnostics and relative planar observation only; it does not
pretend the correlated scan registration is an independent EKF measurement.
A real sensor's beam geometry and extrinsics must replace the simulation values.
"""
import json
from collections import deque
import numpy as np
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from nav_msgs.msg import Odometry
from std_msgs.msg import String
from localization_geometry import pose_matrix,planar,sonar_peaks
from localization_sonar import match_scan


class SonarMatcher(Node):
    def __init__(self):
        super().__init__('rov_sonar_matcher');self.previous=None;self.poses=deque(maxlen=100);self.pending=deque(maxlen=10)
        self.out=self.create_publisher(String,'/localization/sonar_constraint',10)
        self.create_subscription(Image,'/rov/sonar/intensity',self.image,10)
        self.create_subscription(Odometry,'/localization/odom_raw',self.odom,30)
        self.create_timer(.05,self.process)

    def odom(self,msg):
        if max(msg.pose.covariance[::7])>=1:return
        p=msg.pose.pose.position;q=msg.pose.pose.orientation
        self.poses.append((msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9,pose_matrix([p.x,p.y,p.z],[q.x,q.y,q.z,q.w])))

    def image(self,msg):self.pending.append(msg)

    def process(self):
        if not self.poses or not self.pending:return
        msg=self.pending[0];t=msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9
        if self.poses[-1][0]<t:return
        self.pending.popleft();pt,pose=min(self.poses,key=lambda x:abs(x[0]-t))
        if abs(pt-t)>.05:return
        a=np.frombuffer(msg.data,np.float32).reshape(msg.height,msg.step//4)[:,:msg.width]
        points=sonar_peaks(a,.2,.04,100,1,threshold=.1)
        mount=np.eye(3);mount[:2,2]=[.32,0];current=planar(pose)@mount
        if self.previous:
            previous_t,previous_pose,previous_points,previous_z=self.previous
            guess=np.linalg.inv(previous_pose)@current
            delta,detail=match_scan(points,previous_points,guess)
            tilt=np.arccos(np.clip(pose[2,2],-1,1))
            if abs(pose[2,3]-previous_z)>.04 or tilt>.15:
                delta=None;detail.update(accepted=False,reason='fixed_depth_or_tilt_assumption')
            detail.update(t=t,previous_t=previous_t,mode='diagnostic_only',dimensions='x,y,yaw; elevation unresolved')
            if delta is not None:detail['previous_from_current']=delta.tolist()
            self.out.publish(String(data=json.dumps(detail)))
        self.previous=(t,current,points,pose[2,3])


def main():
    rclpy.init();node=SonarMatcher()
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:
        node.destroy_node()
        if rclpy.ok():rclpy.shutdown()

if __name__=='__main__':main()
