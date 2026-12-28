from typing import Literal

import numpy as np
import yaml
from pydantic import BaseModel, Field


class Mission(BaseModel):
    altitude_m: tuple[float, float] = (30.0, 30.0)
    speed_ms: tuple[float, float] = (5.0, 5.0)
    side_m: float = 100.0


class Fault(BaseModel):
    type: Literal["none", "gps_loss", "gps_degraded", "mag_fault", "baro_fault",
                  "battery_sag", "motor_loss", "datalink_loss", "wind_gust"]
    severity: float = Field(1.0, ge=0.0, le=1.0)
    drain_s: float = 300.0  # battery_sag: seconds from full to empty
    t_inject_s: tuple[float, float] = (20.0, 40.0)


class Wind(BaseModel):
    speed_ms: tuple[float, float] = (0.0, 0.0)
    turbulence: float = 0.0


class Scenario(BaseModel):
    id: str
    autopilot: Literal["px4", "ardupilot"] = "px4"
    seed: int = 0
    mission: Mission = Mission()
    fault: Fault
    wind: Wind = Wind()
    strategy: Literal["native", "land_now", "land_det", "divert_straight", "supervisor", "supervisor2", "supervisor3"] = "native"
    timeout_s: float = 300.0


def load(path):
    with open(path) as f:
        return Scenario.model_validate(yaml.safe_load(f))


def resolve(s: Scenario) -> dict:
    """Concrete values for one run. Depends only on the seed and ranges, never on the strategy."""
    rng = np.random.default_rng(s.seed)
    return {
        "altitude_m": float(rng.uniform(*s.mission.altitude_m)),
        "speed_ms": float(rng.uniform(*s.mission.speed_ms)),
        "t_inject_s": float(rng.uniform(*s.fault.t_inject_s)),
        "wind_speed_ms": float(rng.uniform(*s.wind.speed_ms)),
        "wind_dir_deg": float(rng.uniform(0.0, 360.0)),
    }
