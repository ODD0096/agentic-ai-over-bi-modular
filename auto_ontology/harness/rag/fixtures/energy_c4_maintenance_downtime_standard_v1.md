SYNTHETIC DEMO DOCUMENT — Azirra Basin Energy is a fictional company; all facilities, equipment and roles are invented.

# Standard ENG-STD-MNT-01 — Maintenance and downtime management (rev 1)

Owner: Head of Gas Processing. Effective 1 January 2025. Revision 1. Superseded by revision 2 from 1 July 2026.

## 1 Scope

This standard applies to all maintained equipment in the asset register (eam_maint.equipment) at the gas plants, gathering stations, crude terminals and tank farms: compressor trains, gas turbines, dehydration units, separators, transfer pumps, storage tanks and custody meters.

## 2 Work order types and priorities

| Work type | Priority | Meaning |
|---|---|---|
| corrective | P1 | Equipment has failed or is about to fail; start within 24 hours |
| preventive | P3 | Calendar or run-hour based task from the maintenance plan |
| workover | P3 | Planned well intervention |
| inspection | P4 | Statutory or condition inspection |

## 3 Maintenance compliance

Maintenance compliance is the share of preventive work orders completed within 14 days of their due date, measured per facility per month. The group target is set in the policy target register (metric id maintenance_compliance).

## 4 Deferral of preventive work

A preventive work order may be deferred once, by up to one maintenance cycle, with the approval of the Maintenance Manager of the facility. The reason is recorded on the work order. A second deferral of the same task needs the same approval again.

## 5 Downtime recording

Every stop of a producing well or a plant equipment item is recorded as a downtime event with start date, end date, duration in hours, category (planned or unplanned), cause and the linked work order. Lost oil is estimated by the production engineer from the well test rate.

## 6 Plant availability

Compressor availability at the gas plants is measured monthly as running hours over calendar hours for each compressor train. The target is set in the policy target register (metric id plant_availability).

## 7 Reporting

The Maintenance Planner issues a monthly report with compliance by facility, the ten longest downtime events and all open P1 orders older than seven days.

## 8 Review

This standard is reviewed every two years or after a major equipment failure.
