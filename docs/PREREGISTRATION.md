# RecoverBench preregistration

Written before any benchmark results were collected. Changes after the first full grid are recorded below under "Deviations".

## Design
- Each cell is fault x strategy x autopilot, with 30 seeds.
- A seed fixes the injection time, altitude, wind and sensor noise. All strategies see the same seeds (paired design).
- Ground truth for all metrics comes from the simulator, not the autopilot's estimate.

## Metrics
- Time to detect (s): fault injection to the strategy's detection.
- Time to safe state (s): injection to disarmed on the ground, or stable hover above 10 m for 5 s inside a safe zone.
- Landing error (m): distance from touchdown to the nearest safe zone.
- Crash (yes or no): ground contact above 3 m/s vertical speed, or tilt above 60 degrees.
- Energy (Wh): battery energy used from injection to safe state.

## Analysis plan
- Crash rate: Wilson 95% confidence intervals.
- Continuous metrics: bootstrap 95% confidence intervals (10,000 resamples).
- Strategy comparisons: Mann-Whitney U with Cliff's delta, Holm correction across comparisons.
- RQ1: Kendall's tau between strategy rankings on the two autopilots, per fault.
- RQ3: regret against the oracle, with grouped cross-validation by scenario seed.

## Exclusions
Runs where the simulator itself crashes or times out are rerun with the same seed. The number of reruns is reported per cell.

## Hypotheses
- H1: The supervisor lowers crash rate and landing error versus the native failsafe for GPS loss and battery faults on both autopilots.
- H2: Strategy rankings agree across autopilots for sensor faults but differ for motor loss.
- H3: A learned selector does not beat the per-fault best fixed strategy by more than its confidence interval.

## Deviations
(none yet)

## Amendments (made after seeing the first 30-seed GPS-loss grid, 2026-12-22)
- Crash = impact speed > 3 m/s only. An interim rule that also counted peak descent > 5 m/s was tried and reverted: it flagged soft landings (0.67 m/s impact).
- `hard_descent` (peak downward speed > 5 m/s) is reported as a secondary metric.
- Paired seeds make Wilcoxon signed-rank the primary continuous test; Mann-Whitney is reported alongside.
- S2 (land now) currently uses a fixed 1.0 s detection delay as a placeholder. Strategy comparisons are not final until S2 and S3 share one detector.
- Energy is not reported: the SITL battery model is time-based, not load-based.

## Battery fault (registered 2026-12-22, before any battery grid run)
- Injection: at t_inject, set SIM_BAT_DRAIN = D and SIM_BAT_MIN_PCT = 0. Battery then falls at about 100/D %/s from ~50%. The SITL battery is a clock (fixed -1 A, no load model).
- Severity levels: D in {150, 300, 600} s (time to empty from 50%: 75, 150, 300 s).
- Primary outcome: brownout = airborne (alt > 1 m) when battery reaches 0%. Secondary: crash (impact > 3 m/s), margin = (time battery reaches 0%) - (touchdown time), landing distance from nearest safe zone.
- Strategies: S1 native (COM_LOW_BAT_ACT=3, default), S2 land now, S3 supervisor. S2 and S3 use ONE shared battery-drain detector, to be fixed before any grid run.
- Prediction from a single probe (to be tested, not a result): native browns out at D=150 and D=300 and is borderline at D=600; early-landing strategies succeed at all three.
- Known limit: PX4 lands from 5% with ~26 s needed from 30 m, so a brownout for native is a consequence of PX4's emergency threshold and reserve assumptions, not a software bug.

### Battery amendment (2026-12-22, after a 6-run, seed-1 pilot; before any multi-seed battery run)
- The first prediction was wrong for D=300 and D=600: native completed its ~76 s mission and landed normally before the battery reached PX4's critical threshold, so those levels cannot discriminate strategies. They are dropped.
- Revised levels: D in {90, 120, 150} s. Chosen after the pilot, not from a prior power calculation.
- Added primary continuous outcome: margin = (time battery reaches 0%) - (touchdown time); negative = brownout.
- Validity note: battery effects depend on the remaining mission time (~76 s after the fault); a longer mission would make slower drains relevant.
