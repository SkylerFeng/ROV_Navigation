"""Record estimator output and status only, truth excluded."""
import argparse,json
from pathlib import Path
import rclpy
from nav_msgs.msg import Odometry
from tf2_msgs.msg import TFMessage
from rtabmap_msgs.msg import OdomInfo,Info
from std_msgs.msg import String


def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True);rclpy.init();node=rclpy.create_node('localization_recorder')
    handles={}
    def write(kind,value):
        if kind not in handles:handles[kind]=(a.output/(kind+'.jsonl')).open('w',buffering=1)
        handles[kind].write(json.dumps(value,allow_nan=False)+'\n')
    def odom(msg):
        p=msg.pose.pose.position;q=msg.pose.pose.orientation
        write('odom',{'t':msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9,'p':[p.x,p.y,p.z],
                      'q_xyzw':[q.x,q.y,q.z,q.w],'covariance':list(msg.pose.covariance)})
    def info(msg):
        write('odom_info',{'t':msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9,'lost':msg.lost,
                            'inliers':msg.inliers,'features':msg.features,'time_estimation':msg.time_estimation})
    def tf(msg):
        for v in msg.transforms:
            if v.header.frame_id=='map' and v.child_frame_id=='odom':
                q=v.transform.rotation;p=v.transform.translation
                write('map_odom',{'t':v.header.stamp.sec+v.header.stamp.nanosec*1e-9,
                                  'p':[p.x,p.y,p.z],'q_xyzw':[q.x,q.y,q.z,q.w]})
    def navigation(msg):
        p=msg.pose.pose.position;q=msg.pose.pose.orientation
        write('navigation_odom',{'t':msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9,'p':[p.x,p.y,p.z],'q_xyzw':[q.x,q.y,q.z,q.w]})
    node.create_subscription(Odometry,'/rov/odom',navigation,50)
    node.create_subscription(Odometry,'/localization/odom_raw',odom,50)
    node.create_subscription(OdomInfo,'/localization/odom_info',info,50)
    node.create_subscription(TFMessage,'/tf',tf,50)
    node.create_subscription(String,'/localization/sonar_constraint',lambda m:write('sonar',json.loads(m.data)),50)
    node.create_subscription(String,'/localization/status',lambda m:write('status',json.loads(m.data)),50)
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:
        for f in handles.values():f.close()
        node.destroy_node()
        if rclpy.ok():rclpy.shutdown()

if __name__=='__main__':main()
