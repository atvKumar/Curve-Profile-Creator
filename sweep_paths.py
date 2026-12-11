"""Deterministic selected-edge decomposition and sweep path validation (no bpy)."""
import math


def edge_chains(edges):
    """Consume each undirected edge once; split at vertices of degree != 2.
    Return (vertex indices, cyclic), without a duplicated cyclic endpoint.
    Lowest vertex/neighbor index defines the reproducible traversal.
    """
    edges=sorted({tuple(sorted((int(a),int(b)))) for a,b in edges})
    adjacency={}
    for a,b in edges:
        if a==b: raise ValueError("Selected edge has identical vertices")
        adjacency.setdefault(a,[]).append(b)
        adjacency.setdefault(b,[]).append(a)
    for neighbors in adjacency.values(): neighbors.sort()
    remaining=set(edges)
    def key(a,b): return (min(a,b),max(a,b))
    def walk(a,b):
        chain=[a]
        while key(a,b) in remaining:
            remaining.remove(key(a,b))
            chain.append(b)
            if len(adjacency[b])!=2: break
            candidates=[n for n in adjacency[b] if key(b,n) in remaining]
            if not candidates: break
            a,b=b,candidates[0]
        cyclic=chain[0]==chain[-1]
        return (tuple(chain[:-1] if cyclic else chain),cyclic)
    result=[]
    for a in sorted(adjacency):
        if len(adjacency[a])==2: continue
        for b in adjacency[a]:
            if key(a,b) in remaining: result.append(walk(a,b))
    # Sorted pass, not repeatedly finding min in a shrinking set.
    for a,b in edges:
        if (a,b) in remaining: result.append(walk(a,b))
    return result


def validate_paths(paths,cyclic_flags,mode="AUTO",tolerance=1e-5):
    """Validate before allocating Blender data; return dimensions and origin."""
    if mode not in {"AUTO","2D","3D"}: raise ValueError("Unknown path mode")
    if not paths or len(paths)!=len(cyclic_flags): raise ValueError("No selected edge paths")
    points=[]
    for path,closed in zip(paths,cyclic_flags):
        if len(path)<(3 if closed else 2):
            raise ValueError("A cyclic path needs at least three vertices")
        if any(len(p)!=3 or not all(math.isfinite(x) for x in p) for p in path):
            raise ValueError("Path contains non-finite coordinates")
        pairs=list(zip(path,path[1:]))
        if closed: pairs.append((path[-1],path[0]))
        if any(math.dist(a,b)<=1e-9 for a,b in pairs):
            raise ValueError("Selected edges contain a zero-length segment")
        points.extend(path)
    zmin=min(q[2] for q in points);zmax=max(q[2] for q in points)
    planar=zmax-zmin<=tolerance
    if mode=="2D" and not planar:
        raise ValueError("2D requires horizontal coplanar edges; choose Auto or 3D")
    use_2d=mode=="2D" or mode=="AUTO" and planar
    a=points[0]
    origin=(a[0],a[1],sum(q[2] for q in points)/len(points)) if use_2d else tuple(a)
    return ("2D" if use_2d else "3D"),origin
