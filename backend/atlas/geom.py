"""DEFAULT boundaries so the maps work before official data is loaded.
State polygons = Voronoi cells of state centroids clipped to a simplified Nigeria outline; LGA polygons = Voronoi cells
inside each state. APPROXIMATE and for layout only: replace data/boundaries/*.geojson with GRID3/OCHA boundaries."""
import json, math
import numpy as np
OUTLINE = [(2.70,6.40),(3.60,6.42),(4.50,6.28),(5.10,5.85),(5.60,5.20),(6.10,4.30),(6.75,4.35),(7.60,4.55),(8.50,4.60),
 (8.70,5.00),(8.90,5.90),(9.40,6.50),(10.00,7.00),(11.10,6.90),(11.80,7.30),(12.10,7.80),(12.50,8.30),(12.90,9.00),
 (13.70,10.20),(14.20,11.00),(14.65,12.20),(14.60,13.00),(13.60,13.70),(12.00,13.40),(10.80,13.30),(9.00,13.10),
 (7.50,13.80),(5.50,13.70),(4.20,13.40),(3.60,11.90),(3.70,10.00),(3.00,9.10),(2.75,7.80)]

def clip(poly, a, b):
    """Keep the part of `poly` nearer to point a than to point b (Sutherland-Hodgman against the bisector)."""
    ax, ay = a; bx, by = b; mx, my = (ax + bx) / 2, (ay + by) / 2; nx, ny = ax - bx, ay - by
    f = lambda p: (p[0] - mx) * nx + (p[1] - my) * ny
    out = []
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]; fp, fq = f(p), f(q)
        if fp >= 0: out.append(p)
        if (fp >= 0) != (fq >= 0):
            t = fp / (fp - fq); out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out

def voronoi(points, boundary):
    cells = []
    for i, p in enumerate(points):
        cell = boundary
        for j in sorted(range(len(points)), key=lambda j: (points[j][0]-p[0])**2 + (points[j][1]-p[1])**2):
            if j != i and cell: cell = clip(cell, p, points[j])
        cells.append(cell)
    return cells

def inside(pt, poly):
    x, y = pt; c = False
    for i in range(len(poly)):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c

def area(poly):
    return abs(sum(poly[i][0]*poly[(i+1) % len(poly)][1] - poly[(i+1) % len(poly)][0]*poly[i][1] for i in range(len(poly)))) / 2

def scatter(poly, n, rng):
    """n well-spaced random points inside poly (min-distance rejection)."""
    xs, ys = zip(*poly); mind = .55 * math.sqrt(area(poly) / n); pts = []; tries = 0
    while len(pts) < n:
        tries += 1
        if tries % 400 == 0: mind *= .9
        p = (rng.uniform(min(xs), max(xs)), rng.uniform(min(ys), max(ys)))
        if inside(p, poly) and all((p[0]-q[0])**2 + (p[1]-q[1])**2 >= mind**2 for q in pts): pts.append(p)
    return pts

def feature(code, name, poly):
    ring = [[round(x, 3), round(y, 3)] for x, y in poly] + [[round(poly[0][0], 3), round(poly[0][1], 3)]]
    return {"type": "Feature", "properties": {"area_code": code, "name": name}, "geometry": {"type": "Polygon", "coordinates": [ring]}}

def write(path, feats): path.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")))
