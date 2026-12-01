"""Critical coordinate and failure gates, independently constructed inputs."""
import unittest
import numpy as np
from localization_geometry import range_to_z,depth_points,T_BASE_CAMERA,transform_points
from localization_guard import PoseGuard
from localization_sonar import match_scan


class LocalizationTests(unittest.TestCase):
    def test_radial_depth_off_axis(self):
        k=np.array([[1,0,0],[0,1,0],[0,0,1]])
        z=range_to_z(np.array([[2.,np.sqrt(8)]]),k)
        np.testing.assert_allclose(z,[[2,2]],atol=1e-6)
        np.testing.assert_allclose(depth_points(z,k,1),[[0,0,2],[2,0,2]])

    def test_optical_forward_maps_body_forward(self):
        np.testing.assert_allclose(transform_points(np.array([[0.,0.,1.],[1,0,0],[0,1,0]]),T_BASE_CAMERA),[[1.3,0,.1],[.3,-1,.1],[.3,0,-.9]])

    def test_guard_rejects_lost_and_jumps(self):
        g=PoseGuard({'max_covariance':1,'stale_s':.5,'max_speed_m_s':.6,'max_rotation_rad_s':.8,'recovery_frames':2})
        self.assertFalse(g.check(1,np.eye(4),np.eye(6)*.01)[0])
        self.assertTrue(g.check(1.2,np.eye(4),np.eye(6)*.01)[0])
        self.assertEqual(g.check(1.4,np.eye(4),np.eye(6)*9999)[1],'covariance')
        t=np.eye(4);t[0,3]=10
        self.assertEqual(g.check(1.6,t,np.eye(6)*.01)[1],'pose_jump')
        self.assertEqual(g.check(1.2,np.eye(4),np.eye(6)*.01)[1],'nonmonotonic')

    def test_sonar_rigid_transform(self):
        rng=np.random.default_rng(72);source=rng.uniform([-2,-1],[2,1],(400,2))
        a=.025;t=np.array([[np.cos(a),-np.sin(a),.04],[np.sin(a),np.cos(a),-.03],[0,0,1.]])
        target=source@t[:2,:2].T+t[:2,2]
        result,info=match_scan(source,target,np.eye(3))
        self.assertTrue(info['accepted']);np.testing.assert_allclose(result,t,atol=.002)

    def test_sonar_line_degeneracy(self):
        line=np.c_[np.linspace(-3,3,100),np.zeros(100)]
        result,info=match_scan(line,line,np.eye(3));self.assertIsNone(result)
        self.assertFalse(info['accepted'])

if __name__=='__main__':unittest.main()
