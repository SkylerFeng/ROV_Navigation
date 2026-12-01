"""Sensor-only geometry. ENU world, FLU body, RDF optical; metres/seconds."""
import numpy as np
from scipy.spatial.transform import Rotation

# Calibrated simulation mount, not an estimated world pose.
T_BASE_CAMERA = np.array([[0.,0.,1.,.3],[-1.,0.,0.,0.],[0.,-1.,0.,.1],[0.,0.,0.,1.]])


def pose_matrix(p, q_xyzw):
    t=np.eye(4);t[:3,:3]=Rotation.from_quat(q_xyzw).as_matrix();t[:3,3]=p
    return t


def range_to_z(distance, k):
    v,u=np.indices(distance.shape)
    norm=np.sqrt(1+((u-k[0,2])/k[0,0])**2+((v-k[1,2])/k[1,1])**2)
    return np.where(np.isfinite(distance)&(distance>0),distance/norm,0).astype(np.float32)


def depth_points(z,k,stride=4):
    v,u=np.mgrid[0:z.shape[0]:stride,0:z.shape[1]:stride];d=z[::stride,::stride]
    good=np.isfinite(d)&(d>.15)&(d<8.)
    return np.column_stack((((u-k[0,2])*d/k[0,0])[good],((v-k[1,2])*d/k[1,1])[good],d[good]))


def transform_points(points,t):
    return points@t[:3,:3].T+t[:3,3]


def planar(t):
    yaw=np.arctan2(t[1,0],t[0,0]);c,s=np.cos(yaw),np.sin(yaw)
    return np.array([[c,-s,t[0,3]],[s,c,t[1,3]],[0,0,1.]])


def sonar_peaks(intensity,min_range,range_res,hfov,angular_res,threshold=.12):
    """FLS range/azimuth only; projected FLU XY, never a 3D observation.

    OceanSim columns run right to left. Exclude near-field self returns.
    Local peaks reduce thick surfaces. No semantics/privileged ray hits used.
    """
    from scipy.ndimage import maximum_filter1d
    a=np.asarray(intensity,dtype=float)
    peak=(a>=maximum_filter1d(a,5,axis=0))&(a>threshold)
    row,col=np.nonzero(peak)
    ranges=min_range+(row+.5)*range_res
    bearing=np.deg2rad(-hfov/2+(col+.5)*angular_res)
    valid=(ranges>.45)&np.isfinite(ranges)
    p=np.c_[ranges[valid]*np.cos(bearing[valid]),ranges[valid]*np.sin(bearing[valid])]
    if len(p):p=p[np.unique(np.floor(p/.05).astype(int),axis=0,return_index=True)[1]]
    return p
