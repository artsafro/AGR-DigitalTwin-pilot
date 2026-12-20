"""Read-only summaries for a job or a proposed Step 0 census (#2422)."""
from collections import Counter
import re

from dt_ai.core.models import BuildJob


def _rows(data, key, identity):
    rows = data.get(key)
    if not isinstance(rows, list) or any(
        not isinstance(row, dict) or not isinstance(row.get(identity), str) or not row[identity].strip()
        for row in rows
    ):
        raise ValueError(f"Invalid census {key}")
    indexed = {row[identity]: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError(f"Duplicate census {identity} in {key}")
    return indexed


def summarize(data, source_sha256):
    """Compare the operator's source digest without following paths embedded in the census."""
    if not isinstance(data, dict) or data.get("schema") != "agr-scene-census/1":
        if source_sha256 is not None:
            raise ValueError("--source-sha256 applies only to a Step 0 census")
        job = BuildJob.model_validate(data)
        return {"project_id": job.project.project_id, "synthetic": job.project.synthetic,
                "materials": len(job.registry.materials), "surfaces": len(job.master.surfaces)}

    if not re.fullmatch("[0-9a-f]{64}", source_sha256 or "") or data.get("source_sha256") != source_sha256:
        raise ValueError("Step 0 census requires a matching --source-sha256")
    rules = data.get("rules_sha256")
    if data.get("status") != "proposed" or not isinstance(rules, str) or not re.fullmatch("[0-9a-f]{64}", rules):
        raise ValueError("Expected a proposed census with a rules digest")
    layers = _rows(data, "layers", "id")
    objects = _rows(data, "objects", "name")
    unresolved = _rows(data, "unclassified", "name")
    if not objects or "UNCLASSIFIED" not in layers or any(
        not isinstance(obj.get("layer"), str) or obj["layer"] not in layers for obj in objects.values()
    ):
        raise ValueError("Missing census objects or unknown layer")
    counts = Counter(obj["layer"] for obj in objects.values())
    if any(type(row.get("count")) is not int or row["count"] != counts[key] for key, row in layers.items()):
        raise ValueError("Census layer counts disagree with objects")
    if set(unresolved) != {name for name, obj in objects.items() if obj["layer"] == "UNCLASSIFIED"}:
        raise ValueError("Census unclassified list disagrees with objects")
    return {"schema": data["schema"], "status": "proposed", "source_sha256": source_sha256,
            "objects": len(objects), "unclassified": len(unresolved)}
