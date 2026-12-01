"""Novel static buoy proxies used only for frozen generalization evaluation."""
import math


def build_novel_buoys(fixture, part, stage):
    from pxr import Gf, UsdGeom, UsdShade

    descriptions = {
        'ConicalBuoy': 'green conical navigation buoy with white base',
        'CanBuoy': 'red cylindrical can buoy with white band and flat top',
        'SparBuoy': 'yellow thin spar buoy with black bands',
        'TorpedoFloat': 'orange horizontal torpedo-shaped float with tail',
        'NetRingFloat': 'orange annular fishing-net float with an open bore',
        'CrossbarMarker': 'white crossbar marker with blue pole and orange flag',
    }
    positions = [(0., -.32, 1.12), (0., .33, 1.12)]
    for index, name in enumerate(descriptions):
        root = fixture(name, 'buoy', positions[index % 2])
        if name == 'ConicalBuoy':
            part(root+'/Base', 'cylinder', 'white', (.17, .17, .045), (0, 0, -.15))
            part(root+'/Cone', 'cone', 'green', (.17, .17, .19), (0, 0, .045))
        elif name == 'CanBuoy':
            part(root+'/Body', 'cylinder', 'red', (.15, .15, .19))
            part(root+'/Band', 'cylinder', 'white', (.151, .151, .036))
            part(root+'/Eye', 'cylinder', 'black', (.02, .02, .025), (0, 0, .21))
        elif name == 'SparBuoy':
            part(root+'/Spar', 'cylinder', 'yellow', (.042, .042, .28))
            for i, z in enumerate((-.17, .02, .2)):
                part(root+f'/Band{i}', 'cylinder', 'black', (.043, .043, .023), (0, 0, z))
            part(root+'/Cap', 'cone', 'yellow', (.062, .062, .045), (0, 0, .325))
        elif name == 'TorpedoFloat':
            part(root+'/Shell', 'sphere', 'orange', (.09, .24, .09))
            tail = part(root+'/Tail', 'cone', 'white', (.095, .095, .07), (0, .25, 0))
            tail.AddRotateXOp().Set(90.)
            part(root+'/Fin', 'cube', 'orange', (.025, .06, .12), (0, -.21, 0))
        elif name == 'NetRingFloat':
            mesh = UsdGeom.Mesh.Define(stage, root+'/Ring')
            points, counts, indices = [], [], []
            n, m = 48, 20
            for i in range(n):
                theta = 2*math.pi*i/n
                for j in range(m):
                    phi = 2*math.pi*j/m
                    radius = .125+.055*math.cos(phi)
                    points.append(Gf.Vec3f(.055*math.sin(phi), radius*math.cos(theta), radius*math.sin(theta)))
            for i in range(n):
                for j in range(m):
                    counts.append(4)
                    indices.extend([i*m+j, ((i+1)%n)*m+j, ((i+1)%n)*m+(j+1)%m, i*m+(j+1)%m])
            mesh.CreatePointsAttr(points)
            mesh.CreateFaceVertexCountsAttr(counts)
            mesh.CreateFaceVertexIndicesAttr(indices)
            mesh.CreateSubdivisionSchemeAttr('none')
            mesh.CreateDoubleSidedAttr(True)
            material = UsdShade.Material.Get(stage, root.rsplit('/', 1)[0]+'/Material_orange')
            UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(material)
        else:
            part(root+'/Float', 'cube', 'white', (.08, .2, .075), (0, 0, -.08))
            part(root+'/Pole', 'cylinder', 'blue', (.018, .018, .2), (0, 0, .08))
            part(root+'/Flag', 'cube', 'orange', (.012, .095, .055), (0, .085, .25))
    return descriptions
