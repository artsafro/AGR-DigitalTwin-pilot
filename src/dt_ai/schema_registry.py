"""new-case: Domain contracts loaded only for schema export and legacy model lookups."""
from dt_ai.core.adapter_report import AdapterReport
from dt_ai.intake.model import SourcesFile, SpecDraft
from dt_ai.parts.model import PartsList
from dt_ai.spec.model import Spec

DOMAIN_SCHEMAS = {
    "AdapterReport": AdapterReport,
    "Spec": Spec,
    "IntakeSources": SourcesFile,
    "IntakeSpecDraft": SpecDraft,
    "PartsList": PartsList,
}
