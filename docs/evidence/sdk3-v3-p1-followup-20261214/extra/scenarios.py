"""Deterministic P0 condition IDs and explicit inherited lead-world defaults."""
from itertools import product

SEED = 20261109
DT = .05
STEPS = 1200
T4 = tuple(dict(id=f't4-r{radius}-v{speed}',track='T4',radius_m=radius,speed_mps=speed)
           for radius,speed in product((55,100,250),(8,15,22))
           if (radius,speed)!=(55,8))
T6 = (
    *(dict(id=f't6-brake-{accel}', track='T6', scene='lead_brake', speed_mps=15,
            lead_speed_mps=15,gap_m=34,brake_mps2=accel,brake_start_s=1.)
      for accel in (2,4,6,8)),
    *(dict(id=f't6-stopped-v{speed}',track='T6',scene='stop_go',speed_mps=speed,
            lead_speed_mps=0,gap_m=27) for speed in (15,22)),
    *(dict(id=f't6-cut-in-{gap}',track='T6',scene='cut_in',speed_mps=15,
            lead_speed_mps=12,gap_m=gap+6,merge_at_s=2.,gap_at_merge_m=gap,
            brake_mps2=2,brake_start_s=3.) for gap in (8,12)),
)
CASES = {p['id']:p for p in (*T4,*T6)}
