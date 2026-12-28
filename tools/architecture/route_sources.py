"""new-case: source paths shared by architecture maps, call chains and duplicate checks."""
from pathlib import Path

ARCH = Path("docs/architecture")
EVENTS = ARCH / "npm-oks-route.events.yaml"
VPM_EVENTS = ARCH / "vpm-oks-route.events.yaml"
GROUND_EVENTS = ARCH / "ground-route.events.yaml"
CONTEXTS = ARCH / "contexts.yaml"
VPM_CONTEXTS = ARCH / "vpm-oks-contexts.yaml"
GROUND_CONTEXTS = ARCH / "ground-contexts.yaml"
MAF_EVENTS = ARCH / "maf-route.events.yaml"            # #1393
FLORA_EVENTS = ARCH / "flora-route.events.yaml"
PACKAGE_EVENTS = ARCH / "package-route.events.yaml"
MAF_CONTEXTS = ARCH / "maf-contexts.yaml"
FLORA_CONTEXTS = ARCH / "flora-contexts.yaml"
PACKAGE_CONTEXTS = ARCH / "package-contexts.yaml"


def route_events(paths=None):
    """Route name -> events YAML (read at call time so a monkeypatched path is honoured)."""
    paths = globals() if paths is None else paths
    return {"route": paths["EVENTS"], "vpm-route": paths["VPM_EVENTS"], "ground-route": paths["GROUND_EVENTS"],
            "maf-route": paths["MAF_EVENTS"], "flora-route": paths["FLORA_EVENTS"], "package-route": paths["PACKAGE_EVENTS"]}


def context_maps(paths=None):
    """Context map name -> YAML (#1392; read at call time like route_events)."""
    paths = globals() if paths is None else paths
    return {"contexts": paths["CONTEXTS"], "vpm-contexts": paths["VPM_CONTEXTS"], "ground-contexts": paths["GROUND_CONTEXTS"],
            "maf-contexts": paths["MAF_CONTEXTS"], "flora-contexts": paths["FLORA_CONTEXTS"], "package-contexts": paths["PACKAGE_CONTEXTS"]}
