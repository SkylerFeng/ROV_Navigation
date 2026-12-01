"""Validity gate independent of simulator state; fail closed, recover by streak."""
import numpy as np
from scipy.spatial.transform import Rotation


class PoseGuard:
    def __init__(self,config):
        self.c=config;self.last=None;self.streak=0;self.last_stamp=-float('inf')

    def check(self,t,pose,covariance):
        reason=None
        covariance=np.asarray(covariance).reshape(6,6)
        if not np.isfinite(pose).all() or not np.isfinite(covariance).all():reason='nonfinite'
        elif t<=self.last_stamp:reason='nonmonotonic'
        elif np.any(np.diag(covariance)<0) or np.max(np.diag(covariance))>self.c['max_covariance']:reason='covariance'
        elif self.last is not None:
            pt,previous=self.last;dt=t-pt
            if dt>self.c['stale_s']:self.streak=0
            delta=np.linalg.inv(previous)@pose
            angle=Rotation.from_matrix(delta[:3,:3]).magnitude()
            if np.linalg.norm(delta[:3,3])>self.c['max_speed_m_s']*dt+.015 or angle>self.c['max_rotation_rad_s']*dt+.03:reason='pose_jump'
        if t>self.last_stamp:self.last_stamp=t
        if reason:
            self.streak=0
            return False,reason
        self.last=(t,pose.copy());self.streak+=1
        return self.streak>=self.c['recovery_frames'],('tracking' if self.streak>=self.c['recovery_frames'] else 'initializing')
