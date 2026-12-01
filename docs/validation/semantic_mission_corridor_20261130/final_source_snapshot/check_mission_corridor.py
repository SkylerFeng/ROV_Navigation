"""Offline geometry feasibility for an ordered mission; never used by navigation.

Checks real pool static XY prior plus all added colliders at fixed Z=1 m.
All free cells are assumed observed ONLY for this offline upper-bound check.
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy.ndimage import label

from semantic_core import ExplorationGrid
from static_collision_prior import seed_grid

ROOT=Path(__file__).resolve().parents[1]


def geometry(layout, start, output):
    boundary=json.loads((ROOT/'config/platform_water_boundary.json').read_text())
    grid=ExplorationGrid(boundary,.05,.4,obstacle_resolution=.05)
    with np.load(ROOT/'config/maps/platform_static_collision_005.npz') as data:
        seed_grid(grid,data['xy'])
    coords=grid.origin+(np.indices(grid.shape).transpose(1,2,0)+.5)*grid.res
    for o in layout['obstacles']:
        grid.occupied|=(abs(coords-np.array(o['position'][:2]))<=np.array(o['size'][:2])/2).all(-1)
    for _,kind,_,pos,yaw in layout['objects']:
        angle=np.deg2rad(yaw)
        rotation=np.array([[np.cos(angle),np.sin(angle)],[-np.sin(angle),np.cos(angle)]])
        local=(coords-np.array(pos[:2]))@rotation.T
        grid.occupied|=(abs(local)<=np.array([.325,.13] if kind=='pipe' else [.19,.19])).all(-1)
    grid.inflation_metric='euclidean';grid.free=grid.inside&~grid.occupied;grid._safe=None
    safe=grid.safe();labels,_=label(safe)
    connected=(labels==labels[grid.cell(start)])&safe
    costs,_=grid.reachable(start)
    sequence=[layout['objects'][i] for i in (0,1,2)]
    checks=[]
    for name,kind,color,pos,yaw in sequence:
        angle=np.deg2rad(yaw)
        rot=np.array([[np.cos(angle),np.sin(angle)],[-np.sin(angle),np.cos(angle)]])
        local=(coords-np.array(pos[:2]))@rot.T
        half=np.array([.325,.13] if kind=='pipe' else [.19,.19])
        distances=np.linalg.norm(np.maximum(abs(local)-half,0),axis=-1)
        ring=connected&(distances>=.9)&(distances<=1.3)
        visible=[]
        for cell in np.argwhere(ring):
            xy=grid.xy(cell);delta=np.array(pos[:2])-xy;distance=np.linalg.norm(delta)
            # Stop outside the object's own footprint. Everything else may occlude.
            inset=float(np.min(half/np.maximum(abs(rot@(-delta/distance)),1e-12)))
            fraction=max(0,1-(inset+.08)/distance)
            ray=xy+np.linspace(0,fraction,max(2,int(distance/.025)))[:,None]*delta
            cells=np.floor((ray-grid.origin)/grid.res).astype(int)
            if all(grid.valid(tuple(c)) for c in cells) and not grid.occupied[cells[:,0],cells[:,1]].any():
                visible.append(tuple(cell))
        checks.append({'id':name,'connected_standoff_cells':int(ring.sum()),
                       'connected_visible_standoff_cells':len(visible),
                       'shortest_start_to_visible_ring_m':min((costs[c] for c in visible if c in costs),default=None)})
    separation=[]
    for a,b in zip(sequence,sequence[1:]):
        center=float(np.linalg.norm(np.array(a[3][:2])-b[3][:2]))
        # Outer radius overestimates the strict offline accepted parking regions.
        ra=math.hypot(.325,.13) if a[1]=='pipe' else math.hypot(.19,.19)
        rb=math.hypot(.325,.13) if b[1]=='pipe' else math.hypot(.19,.19)
        separation.append({'from':a[0],'to':b[0],'center_distance_m':center,
            'conservative_gap_between_1p5m_surface_regions_m':center-ra-rb-3.})
    report={'start':start,'start_safe':bool(safe[grid.cell(start)]),'inflation_m':.4,
            'targets':checks,'consecutive_target_separation':separation,
            'all_targets_have_connected_visible_parking':all(c['connected_visible_standoff_cells']>0 for c in checks),
            'all_consecutive_offline_parking_regions_disjoint':all(c['conservative_gap_between_1p5m_surface_regions_m']>0 for c in separation),
            'assumptions':'Offline known geometry; all unoccupied interior assumed observed, not runtime input; fixed height projection, not PhysX proof.'}
    output.mkdir(parents=True,exist_ok=False)
    (output/'layout_checks.json').write_text(json.dumps(report,indent=2)+'\n')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle,Circle
    fig,ax=plt.subplots(figsize=(14,7))
    for mask,color in [(grid.occupied,'#555b64'),(connected,'#d8f1ee')]:
        points=coords[mask];ax.scatter(*points.T,s=3,c=color,marker='s')
    for o in layout['obstacles']:
        p=np.array(o['position'][:2]);size=np.array(o['size'][:2])
        ax.add_patch(Rectangle(p-size/2,*size,color='#555b64'))
        ax.annotate(o['name'],p,fontsize=7,xytext=(5,5),textcoords='offset points')
    for i,(name,kind,color,pos,yaw) in enumerate(sequence):
        ax.scatter(*pos[:2],s=140,c='gold' if color=='yellow' else color,marker='s' if kind=='box' else 'o',edgecolor='black')
        ax.annotate(f'{chr(65+i)}: {name}',pos[:2],xytext=(5,8),textcoords='offset points')
        ax.add_patch(Circle(pos[:2],1.2,fill=False,ec=['#17a6cf','#e8ac23','#8a58dc'][i],ls='--'))
    ax.scatter(*start[:2],marker='x',c='black',s=100,label='Start')
    ax.set_aspect('equal');ax.set(xlabel='World X (m)',ylabel='World Y (m)',title='Three distinct ordered targets / actual pool prior + new colliders')
    ax.grid(alpha=.2);ax.legend();fig.tight_layout();fig.savefig(output/'layout.png',dpi=150);plt.close(fig)
    assert report['start_safe'] and report['all_targets_have_connected_visible_parking'] and report['all_consecutive_offline_parking_regions_disjoint'],report
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--layouts',type=Path,default=ROOT/'config/semantic/mission_corridor_scenes.json')
    parser.add_argument('--experiment',type=Path,default=ROOT/'config/experiments/mission_cross_pool.json')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    geometry(json.loads(args.layouts.read_text())[0],json.loads(args.experiment.read_text())['start'],args.output)
