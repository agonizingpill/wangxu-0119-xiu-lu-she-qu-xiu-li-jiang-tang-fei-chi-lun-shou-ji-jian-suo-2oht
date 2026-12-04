"""Declare registrar, conservator, and classroom service commands."""
from domain import discovery, editions, lessons, notebooks, specimens

ALL=("admin","operator","viewer")
DESK=("admin","operator")
ADMIN=("admin",)

OPERATIONS={
    "accession":(specimens.register,DESK),
    "conservation":(specimens.rules,ADMIN),
    "handling-check":(specimens.handling_check,DESK),
    "specimen":(specimens.describe,DESK),
    "specimens":(specimens.present,ALL),
    "notebook-draft":(notebooks.draft,DESK),
    "notebook-review":(notebooks.review,ADMIN),
    "notebook-timeline":(notebooks.history,DESK),
    "notebook-compare":(notebooks.compare,DESK),
    "notebook-sources":(notebooks.sources_of_specimen,DESK),
    "source-eligible":(notebooks.eligible,DESK),
    "edition-stage":(editions.stage,DESK),
    "benchmark-label":(editions.gold,ADMIN),
    "edition-grade":(editions.evaluate,DESK),
    "edition-activate":(editions.activate,ADMIN),
    "edition-report":(editions.report,DESK),
    "edition-impacts":(editions.impacts,DESK),
    "search":(discovery.search,ALL),
    "search-receipt":(discovery.receipt,ALL),
    "kit-assemble":(lessons.assemble,DESK),
    "kit-inspect":(lessons.inspect,DESK),
    "kit-confirm":(lessons.close,DESK),
    "kit-cancel":(lessons.cancel,DESK),
    "kit-observe":(lessons.observe,DESK),
    "kit-observations":(lessons.observation_log,DESK),
}

NO_REPLAY={"specimen","specimens","notebook-timeline","source-eligible","edition-report","search","search-receipt",
           "kit-inspect","kit-observations","notebook-compare","notebook-sources","edition-impacts"}
