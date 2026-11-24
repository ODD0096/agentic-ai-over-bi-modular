"""The metric registry (spec 1.2): a metric is defined once, versioned and approved, and every surface reads it.

* ``definition``  the shape of a metric and the checks on its expression (over a module's data contract);
* ``seed``        the definitions modules ship (``modules/<id>/metrics.yaml``), as version 1 of each metric;
* ``store``       proposed, approved and retired versions in the database (Alembic tables ``metric``,
                  ``metric_version``);
* ``registry``    the definitions in force for an organisation: its modules' seed, overridden by approved versions;
* ``compiler``    metric + dimensions + period + filters → one read-only SQL statement through the binding;
* ``lineage``     which warehouse table and column a contract column is read from (the binding's CTEs);
* ``conflicts``   where another source (glossary, measure files, dashboard cards) defines a metric differently;
* ``measures``    the verification gate's measure definitions, generated from the registry;
* ``router``      the API behind Admin → Data → Metrics.
"""
