"""ROS integration: estimated pose/depth/TF ownership and fail-closed control feed."""
import time,unittest
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.executors import SingleThreadedExecutor
from sensor_msgs.msg import Image,CameraInfo,PointCloud2
from nav_msgs.msg import Odometry
from geometry_msgs.msg import PoseStamped,TransformStamped
from std_msgs.msg import Header,String
from tf2_ros import TransformBroadcaster
from localization_bridge import Bridge


class BridgeIntegration(unittest.TestCase):
    def test_sensor_geometry_and_rejection(self):
        rclpy.init();driver=Node('localization_test_driver');bridge=Bridge(np.eye(4));executor=SingleThreadedExecutor();executor.add_node(driver);executor.add_node(bridge)
        tf=TransformBroadcaster(driver);received={'pose':[],'odom':[],'cloud':[],'status':[]}
        topics=[('pose',PoseStamped,'/rov/camera_pose'),('odom',Odometry,'/rov/odom'),('cloud',PointCloud2,'/rov/cloud_world'),('status',String,'/localization/status')]
        for key,typ,topic in topics:driver.create_subscription(typ,topic,lambda msg,k=key:received[k].append(msg),50)
        odom=driver.create_publisher(Odometry,'/localization/odom_raw',10);info=driver.create_publisher(CameraInfo,'/rov/camera_info',10);depth=driver.create_publisher(Image,'/rov/depth_range',10)
        def spin(seconds):
            deadline=time.monotonic()+seconds
            while time.monotonic()<deadline:executor.spin_once(timeout_sec=.01)
        def frame(x=0.):
            st=driver.get_clock().now().to_msg();h=Header(stamp=st,frame_id='front_camera')
            tr=TransformStamped(header=Header(stamp=st,frame_id='map'),child_frame_id='odom');tr.transform.rotation.w=1.;tf.sendTransform(tr)
            info.publish(CameraInfo(header=h,width=4,height=4,k=[2.,0.,2.,0.,2.,2.,0.,0.,1.]))
            z=np.full((4,4),2.,np.float32);depth.publish(Image(header=h,width=4,height=4,encoding='32FC1',step=16,data=z.tobytes()))
            spin(.03)
            msg=Odometry(header=Header(stamp=st,frame_id='odom'),child_frame_id='base_link');msg.pose.pose.position.x=x;msg.pose.pose.orientation.w=1.;msg.pose.covariance=(np.eye(6)*.01).ravel().tolist();odom.publish(msg);spin(.08)
        try:
            spin(.8)
            for _ in range(15):frame()
            self.assertTrue(received['odom']);self.assertTrue(received['pose']);self.assertTrue(received['cloud'])
            pose=received['pose'][-1];self.assertAlmostEqual(pose.pose.position.x,.3,places=6);self.assertAlmostEqual(pose.pose.position.z,.1,places=6)
            cloud=received['cloud'][-1];self.assertEqual(cloud.header.stamp,pose.header.stamp)
            # Jump is rejected and output goes stale; no automatic handover to truth.
            before=len(received['odom'])
            for _ in range(3):frame(4.)
            spin(.7)
            self.assertEqual(len(received['odom']),before)
            statuses=[__import__('json').loads(m.data)['state'] for m in received['status']]
            self.assertIn('pose_jump',statuses);self.assertIn('STALE_STOP_RESTART_REQUIRED',statuses)
            for _ in range(8):frame(0.)
            self.assertEqual(len(received['odom']),before)
            inputs={v.topic_name for v in bridge.subscriptions}
            self.assertFalse(any('/truth' in name for name in inputs))
        finally:
            executor.shutdown();bridge.destroy_node();driver.destroy_node()
            if rclpy.ok():rclpy.shutdown()

if __name__=='__main__':unittest.main()
