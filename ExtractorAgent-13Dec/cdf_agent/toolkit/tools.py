"""Wrap the ontology functions as agent tools, bound to one customer."""
from langchain_core.tools import tool

from . import ontology, planner
from . import repo as repo_checks


def make_tools(cdf, customer, repo):
    @tool
    def plan_extractor(
        external_id: str = "",
        destination: str = "",
        module: str = "",
        source: str = "",
        table: str = "",
        name: str = "",
        source_type: str = "",
        view: str = "",
        schedule: str = "",
        raw_db: str = "",
        raw_table: str = "",
    ) -> dict:
        """Plan any custom extractor. Returns the Toolkit module, the function folder
        cdf deploy will ship, and the pattern skill to follow. Call this before writing.
        Pass external_id, or source and table. destination is raw, datapoints or instances.
        Leave module empty to use the customer default. Unknown sources are allowed."""
        spec = {
            "external_id": external_id,
            "destination": destination,
            "module": module,
            "source": source,
            "table": table,
            "name": name,
            "source_type": source_type,
            "view": view,
            "schedule": schedule,
            "raw_db": raw_db,
            "raw_table": raw_table,
        }
        return planner.plan_custom_extractor(
            {key: value for key, value in spec.items() if value},
            customer,
            cdf,
        )

    @tool
    def resolve_target(source: str, table: str) -> dict:
        """Map a source system table already listed in the customer file to its target view,
        extractor pattern, Toolkit module path, access method and ID convention."""
        return ontology.resolve_target(source, table, customer, cdf)

    @tool
    def rules_for(view: str, pattern: str, source: str = "") -> list[dict]:
        """List the rules (core and customer) that apply to a target view and
        extractor pattern. Always call this before writing, testing or reviewing.
        A view that is not in the customer file still returns the global and pattern rules."""
        if view:
            try:
                return ontology.rules_for(view, pattern, cdf, customer)
            except KeyError:
                pass
        return ontology.rules_for_unlisted(pattern, cdf, customer, source=source)

    @tool
    def existing_for(source: str, external_id: str = "", module: str = "") -> dict:
        """Check the target repo for an existing module or function.
        Status is none, partial or exact for this external id. module_exists means the
        module is already there and a new function should be added to it.
        Always call this before writing anything."""
        return repo_checks.find_existing(
            repo,
            source,
            customer,
            external_id=external_id or None,
            module=module or None,
        )

    return plan_extractor, resolve_target, rules_for, existing_for
