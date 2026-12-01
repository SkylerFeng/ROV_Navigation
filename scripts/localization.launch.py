"""RGB-D + IMU prediction, RTAB-Map map correction. No ground truth inputs."""
import json
from pathlib import Path
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument,ExecuteProcess,OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch.conditions import IfCondition
from launch_ros.parameter_descriptions import ParameterValue


def setup(context):
    root=Path(__file__).resolve().parents[1]
    cfg=json.loads(Path(LaunchConfiguration('config').perform(context)).read_text())
    icp=cfg.get('backend','rgbd')=='icp'
    if cfg.get('backend','rgbd') not in ('icp','rgbd'):raise ValueError('Supported backends: icp, rgbd')
    sim=ParameterValue(LaunchConfiguration('use_sim_time'),value_type=bool)
    imu=ParameterValue(LaunchConfiguration('use_imu'),value_type=bool)
    common={'use_sim_time':sim,'frame_id':'base_link','odom_frame_id':'odom','publish_tf':True,
            'approx_sync':False,'sync_queue_size':30,'qos':1,'wait_for_transform':.2}
    nodes=[
        DeclareLaunchArgument('use_sim_time',default_value='true'),
        DeclareLaunchArgument('use_imu',default_value='true'),
        DeclareLaunchArgument('bridge',default_value='false'),
        DeclareLaunchArgument('initial_x',default_value='0'),
        DeclareLaunchArgument('initial_y',default_value='0'),
        DeclareLaunchArgument('initial_z',default_value='0'),
        DeclareLaunchArgument('initial_roll',default_value='0'),
        DeclareLaunchArgument('initial_pitch',default_value='0'),
        DeclareLaunchArgument('initial_yaw',default_value='0'),
        DeclareLaunchArgument('imu_topic',default_value='/rov/imu'),
        DeclareLaunchArgument('database',default_value=str(root/'logs/localization/rtabmap.db')),
        DeclareLaunchArgument('mapping_memory',default_value='true'),
        DeclareLaunchArgument('map_initial_pose',default_value=''),
        ExecuteProcess(cmd=['python3',str(root/'scripts/localization_bridge.py'),'--config',LaunchConfiguration('config'),'--world-from-map',
                            LaunchConfiguration('initial_x'),LaunchConfiguration('initial_y'),LaunchConfiguration('initial_z'),
                            LaunchConfiguration('initial_roll'),LaunchConfiguration('initial_pitch'),LaunchConfiguration('initial_yaw'),'--ros-args','-p',['use_sim_time:=',LaunchConfiguration('use_sim_time')]],
                       condition=IfCondition(LaunchConfiguration('bridge')),output='screen'),
        ExecuteProcess(cmd=['python3',str(root/'scripts/localization_sonar_node.py'),'--ros-args','-p',
                            ['use_sim_time:=',LaunchConfiguration('use_sim_time')]],
                       condition=IfCondition(LaunchConfiguration('bridge')),output='screen'),
        Node(package='imu_filter_madgwick',executable='imu_filter_madgwick_node',name='rov_imu_orientation',
             parameters=[{'use_sim_time':sim,'use_mag':False,'publish_tf':False,'world_frame':'enu','gain':.05}],
             remappings=[('imu/data_raw','/rov/imu_raw'),('imu/data','/rov/imu_attitude')]),
        ExecuteProcess(cmd=['python3',str(root/'scripts/localization_imu.py'),'--ros-args','-p',
                            ['use_sim_time:=',LaunchConfiguration('use_sim_time')]],output='screen'),
        Node(package='rtabmap_odom',executable='icp_odometry' if icp else 'rgbd_odometry',name='rov_sensor_odometry',
             parameters=[{**common,**cfg['odometry'],'wait_imu_to_init':imu,'publish_null_when_lost':True,'scan_cloud_max_points':20000}],
             remappings=[('scan_cloud','/localization/cloud_camera'),('rgb/image','/localization/rgb'),('depth/image','/localization/depth_z'),
                         ('rgb/camera_info','/localization/camera_info'),('imu',LaunchConfiguration('imu_topic')),
                         ('odom','/localization/odom_raw'),('odom_info','/localization/odom_info')]),
        Node(package='rtabmap_slam',executable='rtabmap',name='rov_rtabmap',
             parameters=[{**common,**cfg['mapping'],'map_frame_id':'map','subscribe_depth':True,
                          'database_path':LaunchConfiguration('database'),
                          'initial_pose':ParameterValue(LaunchConfiguration('map_initial_pose'),value_type=str),
                          'Mem/IncrementalMemory':ParameterValue(LaunchConfiguration('mapping_memory'),value_type=str),
                          'Mem/InitWMWithAllNodes':'true'}],
             remappings=[('rgb/image','/localization/rgb'),('depth/image','/localization/depth_z'),
                         ('rgb/camera_info','/localization/camera_info'),('odom','/localization/odom_raw'),
                         ('imu','/rov/imu')]),
    ]
    return nodes


def generate_launch_description():
    root=Path(__file__).resolve().parents[1]
    return LaunchDescription([DeclareLaunchArgument("config",default_value=str(root/"config/localization/depth_icp.json")),OpaqueFunction(function=setup)])
