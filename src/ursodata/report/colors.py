"""The color sets of the figures, without matplotlib."""
from __future__ import annotations

from . import looks as L

OKABE = ["#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7", "#000000", "#999999"]
URSUS = ["#d19a66", "#8a5a2b", "#4f7cac", "#6aa84f", "#c0504d", "#8e7cc3", "#e2c08d", "#3d85c6", "#a64d79", "#76a5af", "#b45f06", "#93c47d"]
SCANPY = ["#1f77b4", "#ff7f0e", "#279e68", "#d62728", "#aa40fc", "#8c564b", "#e377c2", "#b5bd61", "#17becf", "#aec7e8",
          "#ffbb78", "#98df8a", "#ff9896", "#c5b0d5", "#c49c94", "#f7b6d2", "#dbdb8d", "#9edae5", "#ad494a", "#8c6d31"]
SETS = {"okabe": OKABE, "ursus": URSUS, "scanpy": SCANPY,          # below: matplotlib's own, written out so that the app needn't load it to show them
        "tab10": ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf"],
        "set2": ["#66c2a5", "#fc8d62", "#8da0cb", "#e78ac3", "#a6d854", "#ffd92f", "#e5c494", "#b3b3b3"],
        "dark2": ["#1b9e77", "#d95f02", "#7570b3", "#e7298a", "#66a61e", "#e6ab02", "#a6761d", "#666666"],
        "paired": ["#a6cee3", "#1f78b4", "#b2df8a", "#33a02c", "#fb9a99", "#e31a1c", "#fdbf6f", "#ff7f00", "#cab2d6", "#6a3d9a", "#ffff99", "#b15928"]}


def palette(name, n, look="ursodata", violin=False):
    if name == "look": return L.colors(look, n, violin)
    base = SETS.get(name, SETS["tab10"])
    if n > len(base): base = base + SCANPY
    return [base[i % len(base)] for i in range(n)]
