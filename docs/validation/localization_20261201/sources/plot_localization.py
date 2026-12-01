"""Standalone publication-friendly evidence from offline scored trajectories."""
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
raw=ROOT/'logs/localization_eval_20261201';out=ROOT/'docs/validation/localization_20261201';out.mkdir(parents=True,exist_ok=True)
fig,axes=plt.subplots(2,2,figsize=(11,8))
for ax,(name,title) in zip(axes.ravel(),[('complexity25','Forward and turn'),('complexity_sweep29','Lateral sweep'),('complexity_reverse30','Reverse and return'),('complexity_yaw28','Large yaw scan')]):
 d=np.load(raw/name/'scored.npz');r=json.load(open(raw/name/'evaluation.json'))
 ax.plot(d['gt'][:,0],d['gt'][:,1],c='black',lw=2,label='Physics reference')
 ax.plot(d['estimate'][:,0],d['estimate'][:,1],c='#0077b6',ls='--',lw=1.5,label='Depth ICP + IMU')
 ax.set(title=f'{title}\nRMSE {r["ate_rmse_m"]*100:.2f} cm; max {r["ate_max_m"]*100:.2f} cm',xlabel='World X (m)',ylabel='World Y (m)');ax.axis('equal');ax.grid(alpha=.25);ax.legend(fontsize=8)
fig.suptitle('Simulation sensor-only localization; first-pose SE(3) alignment, no scale fit',fontsize=11);fig.tight_layout();fig.savefig(out/'trajectories.png',dpi=180);plt.close(fig)
fig,ax=plt.subplots(figsize=(10,4))
for name,label in [('roi_flow03','Visual optical flow (forward)'),('complexity25','Depth ICP (forward)'),('final_noise34','Depth ICP (noisy depth)'),('depth_blackout35','Depth ICP (5 s no depth)')]:
 d=np.load(raw/name/'scored.npz');ax.plot(d['t'],d['error'],label=label)
ax.axhline(.3,ls=':',c='red',label='Max-error acceptance limit');ax.set(xlabel='Simulation time (s)',ylabel='Position error (m)',title='Failures retained: loss of depth is not a validated recovery mode');ax.legend(fontsize=9);ax.grid(alpha=.25);fig.tight_layout();fig.savefig(out/'errors.png',dpi=180);plt.close(fig)
