# -*- coding: utf-8 -*-
"""Read the cutouts of a plate DXF, as made by plate generators such as Yet Another Keyboard Builder"""

from collections import Counter

import FreeCAD
import Import
import Part

from .ks_draw import _edgeToGeometry

TOL = 1e-3  # end points closer than this are one point; ai03 files have gaps of up to 1.6e-7 mm, Cipulot files up to 6.6e-5 mm


def _snapper(tol):
    """Return a function that maps each point to the first earlier point closer than `tol`."""
    grid = {}

    def snap(p):
        i, j = round(p.x / tol), round(p.y / tol)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                q = grid.get((i + di, j + dj))
                if q is not None and (p - q).Length < tol:
                    return q
        return grid.setdefault((i, j), p)

    return snap


def readDxfLoops(path, drop_frame=True, origin="Center"):
    """Read a plate DXF and return edgesToLoops() of its edges."""

    active = FreeCAD.ActiveDocument
    tmp = FreeCAD.newDocument("kle2freecad_dxf", hidden=True, temp=True)
    try:
        FreeCAD.setActiveDocument(tmp.Name)  # the importer adds its layer groups to the active document
        Import.readDXF(path, tmp.Name, True)
        tmp.recompute()
        edges = [e for o in tmp.Objects if hasattr(o, "Shape") for e in o.Shape.Edges]
    finally:
        FreeCAD.closeDocument(tmp.Name)
        if active:
            FreeCAD.setActiveDocument(active.Name)
    return edgesToLoops(edges, drop_frame, origin)


def edgesToLoops(edges, drop_frame=True, origin="Center"):
    """Return geometry groups and the number of skipped open chains.
    Use the frame bounds for the origin, or all edge bounds when there is no frame."""

    # drop edges that the snap would shrink to one point: two ends within TOL of one earlier point
    # can be up to 2 * TOL apart (Cipulot files have lines of 1e-6 to 1e-4 mm)
    edges = [e for e in edges if e.Length >= 2 * TOL]
    groups = Part.sortEdges(edges, TOL)
    boxes = [Part.Compound(g).BoundBox for g in groups]
    frame = max(range(len(groups)), key=lambda i: boxes[i].XLength * boxes[i].YLength, default=None)
    if frame is not None and all(boxes[frame].isInside(b) for i, b in enumerate(boxes) if i != frame):
        bounds = boxes[frame]
    else:  # no frame: center on all cutouts
        frame = None
        bounds = Part.Compound(edges).BoundBox

    x = bounds.XMin if origin in ("Top left", "Bottom left") else bounds.XMax if origin in ("Top right", "Bottom right") else bounds.Center.x
    y = bounds.YMax if origin in ("Top left", "Top right") else bounds.YMin if origin in ("Bottom left", "Bottom right") else bounds.Center.y
    shift = FreeCAD.Vector(-x, -y, 0)
    snap = _snapper(TOL)
    loops, skipped = [], 0
    for i, group in enumerate(groups):
        if drop_frame and i == frame:
            continue
        geoms = [_edgeToGeometry(e.translated(shift), snap) for e in group]
        # closed: every end point is shared by an even number of edges (circles have no ends)
        ends = Counter(tuple(snap(p)) for g in geoms if not isinstance(g, Part.Circle) for p in (g.StartPoint, g.EndPoint))
        if not drop_frame or all(n % 2 == 0 for n in ends.values()):
            loops.append(geoms)
        else:
            skipped += 1
    return loops, skipped
