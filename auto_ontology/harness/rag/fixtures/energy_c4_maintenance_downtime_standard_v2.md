SYNTHETIC DEMO DOCUMENT — Azirra Basin Energy is a fictional company; all facilities, equipment and roles are invented.

# Standard ENG-STD-MNT-01 — Maintenance and downtime management (rev 2)

Owner: Head of Gas Processing. Effective 1 July 2026. Revision 2. Replaces revision 1 (effective 1 January 2025).

## 0 What changed in revision 2

- §3: the compliance window is shortened from 14 days to 7 days after the due date.
- §4: a preventive task on a compressor train may no longer be deferred twice by the facility alone; the second deferral needs the Head of Gas Processing.
- §5.1 added: lessons from the compressor C-202 deferrals.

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

Maintenance compliance is the share of preventive work orders completed within 7 days of their due date, measured per facility per month. The group target is at least 90 percent for all facilities (policy target register, metric id maintenance_compliance, set by the Maintenance Planner).

## 4 Deferral of preventive work

A preventive work order may be deferred once, by up to one maintenance cycle, with the approval of the facility Maintenance Manager. For compressor trains and gas turbines, any second or later deferral of the same task needs the written approval of the Head of Gas Processing, and the Group Controller is informed because a deferral moves maintenance cost into a later period.

## 5 Downtime recording

Every stop of a producing well or a plant equipment item is recorded as a downtime event with start date, end date, duration in hours, category (planned or unplanned), cause and the linked work order. Lost oil is estimated by the production engineer from the well test rate.

### 5.1 Lessons from compressor C-202

Five preventive work orders on compressor train C-202 at East Gas Plant (EQ-C-202, work orders WO-000686 to WO-000690, due between 2026-03-08 and 2026-07-14) were deferred. The train then failed: downtime event DT-00024, "Compressor C-202 bearing failure (high vibration)", ran from 2026-08-12 to 2026-09-16, a duration of 840 hours. This revision exists to stop repeated deferral on critical rotating equipment without escalation.

## 6 Plant availability

Compressor availability at the gas plants is measured monthly as running hours over calendar hours for each compressor train. The target is at least 97 percent at the gas plants (metric id plant_availability). The vibration alarm level for compressor trains is 7.1 mm/s; a reading above it opens a P1 corrective work order.

## 7 Reporting

The Maintenance Planner issues a monthly report with compliance by facility, the ten longest downtime events, every deferred preventive order on rotating equipment, and all open P1 orders older than seven days.

## 8 Review

This standard is reviewed every two years or after a major equipment failure.
