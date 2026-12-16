# RecoverBench scope

**Title:** RecoverBench: A Cross-Simulator Benchmark and Supervisory Selector for UAV Failure Recovery

## Problem
Drones fail in flight (motor loss, GPS dropout, battery sag, sensor faults, wind). Failsafe logic is tuned per autopilot and rarely compared across simulators, so it is unclear which recovery strategies hold up.

## Research questions
1. RQ1: Do recovery strategies rank the same way on PX4 and ArduPilot for each fault type? (Kendall's tau per fault)
2. RQ2: How much does a supervisor improve on each autopilot's native failsafe?
3. RQ3: How close can a learned strategy selector get to the oracle (best strategy per scenario)? (regret)
4. RQ4 (optional): Does telemetry anomaly detection flag a fault earlier than the autopilot's own detection?

## Minimum viable benchmark (must ship)
- PX4 SITL and ArduPilot SITL
- 5 fault types: GPS loss, battery sag, magnetometer fault, RC or datalink loss, motor loss
- 3 strategies: S1 native failsafe, S2 land now, S3 supervisor (state machine with A* diversion)
- 30 seeded repetitions per cell, paired across strategies
- 5 metrics: time to detect, time to safe state, landing error, crash rate, energy
- Confidence intervals and a reproducible report

## Target
8 fault types, learned selector (RQ3), public dataset with a DOI, dashboard.

## Stretch (only if ahead of schedule)
Wind and turbulence models, signal temporal logic safety monitors, RL recovery policies, hardware-in-the-loop with a Pixhawk.

## Out of scope
Real flights, new low-level controllers, any hardware.

## Pinned environment
- PX4 v1.17.0 (Docker image rb-px4, Ubuntu 22.04), Gazebo 8.16.0, vehicle x500
- MAVSDK-Python < 4
- ArduPilot version: to be pinned in Phase 5

## Success criteria
- One command regenerates every headline figure from raw logs.
- Every result has a confidence interval.
- Cross-simulator differences are explained against a parameter-parity table.

## Order of cuts if time runs short
Stretch items, then anomaly detection, then faults 6 to 8, then the learned selector, then ArduPilot wind conditions. Never fewer than 20 seeds per cell, and never drop confidence intervals.
