import copy,json,tempfile,unittest
from pathlib import Path
import cv2
import numpy as np
from semantic_vision import VisionFrontend,load_vision,enhance
from underwater_optics import restore,luminance_fusion,to_domain,from_domain
from calibrate_underwater_color import fit_color,calibrate
from validate_underwater_geometry import validate
from calibrate_underwater_camera import fit_observations


class OpticsTests(unittest.TestCase):
    def setUp(self):
        cv2.setNumThreads(1);self.cfg=load_vision()

    def test_luma_fusion_preserves_chromaticity_on_odd_and_tiny_images(self):
        rng=np.random.default_rng(1)
        for shape in ((39,53),(1,1),(5,7)):
            rgb=rng.integers(20,210,(*shape,3),dtype=np.uint8)
            out=luminance_fusion(rgb,self.cfg)
            ratio=lambda a:a.astype(float)/a.sum(axis=2,keepdims=True)
            np.testing.assert_allclose(ratio(out),ratio(rgb),atol=.006)
            self.assertTrue((out.max(axis=2)>=rgb.max(axis=2)).all())
        black=np.zeros((8,12,3),np.uint8)
        np.testing.assert_array_equal(luminance_fusion(black,self.cfg),black)

    def test_srgb_domain_roundtrip_and_hue_safe_gamut(self):
        rgb=np.array([[[2,20,235],[255,10,1],[80,80,80]]],np.uint8)
        np.testing.assert_array_equal(from_domain(to_domain(rgb,'srgb_linear'),'srgb_linear'),rgb)
        out=from_domain(np.array([[[1.5,.75,.3]]]),'renderer_ldr')
        np.testing.assert_array_equal(out,[[[255,128,51]]])

    def test_new_restore_rejects_invalid_range_edges_and_wrong_scatter(self):
        cfg=copy.deepcopy(self.cfg);cfg['method']='calibrated_restore'
        rgb=np.full((20,24,3),[20,50,80],np.uint8);z=np.full((20,24),2.,np.float32)
        z[:,12:]=5;z[0]=np.nan;z[1]=0;z[2]=np.inf
        before=z.copy();out=enhance(rgb,z,cfg)
        np.testing.assert_array_equal(out[:3],rgb[:3]);np.testing.assert_array_equal(out[:,11:13],rgb[:,11:13])
        np.testing.assert_array_equal(z,before)
        cfg['veiling_rgb']=[1,1,1];cfg['backscatter_rgb']=[2,2,2]
        out,meta=restore(rgb,z,cfg)
        np.testing.assert_array_equal(out,rgb);self.assertGreater(meta['restoration_rejected_fraction'],.3)
        np.testing.assert_array_equal(enhance(rgb,z,cfg),rgb)

    def test_known_inverse_and_weak_signal_fallback(self):
        cfg=copy.deepcopy(self.cfg);cfg['restoration']['edge_guard_px']=0;cfg['restoration']['support_fade_px']=0
        clear=np.full((16,20,3),[70,110,155],np.uint8);z=np.full((16,20),2.)
        x=clear/255*np.exp(-z[...,None]*np.array(cfg['attenuation_rgb']))+np.array(cfg['veiling_rgb'])*(-np.expm1(-z[...,None]*np.array(cfg['backscatter_rgb'])))
        rgb=np.uint8(np.rint(x*255));out,meta=restore(rgb,z,cfg)
        self.assertLess(np.abs(out.astype(float)-clear).max(),2)
        cfg['attenuation_rgb']=[2,2,2]
        np.testing.assert_array_equal(restore(rgb,z,cfg)[0],rgb)

    def test_optical_z_conversion_precedes_remap(self):
        k=np.array([[32.,0,15],[0,34,10],[0,0,1]])
        rgb=np.full((21,31,3),90,np.uint8);z=np.full((21,31),2.,np.float32)
        d=np.array([.1,.01,.001,-.001,0])
        cfg={**self.cfg,'input_depth_type':'optical_z'}
        _,_,ranges,_,meta=VisionFrontend(cfg).process(rgb,z,k,d)
        mx,my=cv2.initUndistortRectifyMap(k,d,None,k,(31,21),cv2.CV_32FC1)
        v,u=np.mgrid[:21,:31];uv=np.stack([u,v],axis=-1).astype(float).reshape(-1,1,2)
        rays=cv2.undistortPoints(uv,k,d).reshape(21,31,2)
        expected=cv2.remap((2*np.sqrt(1+(rays*rays).sum(2))).astype(np.float32),mx,my,cv2.INTER_NEAREST,borderMode=cv2.BORDER_CONSTANT,borderValue=float('nan'))
        np.testing.assert_allclose(ranges,expected,atol=1e-5,equal_nan=True)
        self.assertEqual(meta['output_depth_type'],'ray_range')

    def test_unsupported_zero_distortion_and_bad_profile_fail_before_localization(self):
        rgb=np.zeros((5,6,3),np.uint8);z=np.ones((5,6));k=np.eye(3)
        with self.assertRaises(ValueError):VisionFrontend(self.cfg).process(rgb,z,k,[0]*4,'equidistant')
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'invalid.json'
            for patch in ({'restoration':{'range_m':[2,1]}},{'restoration':{'edge_guard_px':True}},
                          {'luma_fusion':{'levels':6}},{'input_depth_type':'guess'}):
                p.write_text(json.dumps(patch))
                with self.assertRaises(ValueError):load_vision(p)

    def test_color_fit_handles_unidentifiable_scatter_and_recovers_other_channels(self):
        rng=np.random.default_rng(9);j=rng.integers(20,200,(1800,3),dtype=np.uint8);z=rng.uniform(.3,5,1800)
        a=np.array([.2,.08,.04]);b=np.array([0,.18,.3]);veil=np.array([0,.3,.22])
        i=np.uint8(np.rint((j/255*np.exp(-z[:,None]*a)+veil*(-np.expm1(-z[:,None]*b)))*255))
        patch,report=fit_color(i,j,z,max_samples=1800)
        np.testing.assert_allclose(patch['attenuation_rgb'],a,atol=.004)
        np.testing.assert_allclose(patch['backscatter_rgb'][1:],b[1:],atol=.015)
        self.assertFalse(report['channels'][0]['backscatter_identifiable'])
        self.assertEqual(patch['veiling_rgb'][0],0)
        with self.assertRaises(ValueError):fit_color(i,j,np.ones(len(z)))

    def test_duplicate_reference_cannot_be_independent_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'pair.npz';np.savez(p,rgb=np.ones((4,4,3)),reference=np.ones((4,4,3)),depth=np.ones((4,4)))
            with self.assertRaises(ValueError):calibrate([p],[p],p.with_suffix('.json'),p.with_suffix('.report.json'))

    def test_independent_length_validation_detects_wrong_intrinsics(self):
        k=np.array([[400.,0,320],[0,405,240],[0,0,1]])
        d=np.array([.25,.04,.005,-.003,0])
        pts=np.array([[-.6,.3,2.],[.6,.3,2.]],float)
        uv,_=cv2.projectPoints(pts,np.zeros(3),np.zeros(3),k,d)
        m=[{'id':'independent_bar','pixels':uv.reshape(-1,2).tolist(),'depths_m':np.linalg.norm(pts,axis=1).tolist(),'known_length_m':1.2}]
        cal={'model':'plumb_bob','resolution':[640,480],'k':k.tolist(),'d':d.tolist()}
        report=validate(cal,m)
        self.assertLess(report['max_absolute_relative_error'],1e-5)
        wrong=copy.deepcopy(cal);wrong['k'][0][0]*=1.2
        self.assertGreater(validate(wrong,m)['max_absolute_relative_error'],.1)

    def test_training_outlier_is_reported_without_using_holdout_for_selection(self):
        rng=np.random.default_rng(13);k=np.array([[580.,0,320],[0,585,240],[0,0,1]])
        grid=np.zeros((54,3),np.float32);grid[:,:2]=np.mgrid[:9,:6].T.reshape(-1,2)*.025
        corners=[]
        for n in range(20):
            r=rng.uniform(-.4,.4,3);t=np.array([-.1,-.06,.65+rng.uniform(-.1,.1)])
            uv,_=cv2.projectPoints(grid,r,t,k,np.zeros(5));uv+=rng.normal(0,.03,uv.shape)
            if n==3:uv+=rng.normal(0,4,uv.shape)
            corners.append(uv)
        report=fit_observations(corners,[str(i) for i in range(20)],(640,480),grid)
        self.assertIn('3',report['rejected_train_images'])
        self.assertLess(abs(report['k'][0][0]/580-1),.02)
        self.assertFalse(report['metric_validation_complete'])
        self.assertTrue(all(e['pose_corners']==27 and e['test_corners']==27 for e in report['holdout']))


if __name__=='__main__':unittest.main()
