"""
Emergency department (ED) discrete-event model in SimPy  -  T-502-HERM teaching example

Based on: Duguay, C. R. and Chetouane, F. (2007). Modeling and improving emergency
department systems using discrete event simulation. SIMULATION 83(4), 311-320.
Inputs come from the paper's Tables 2-4. The paper used Arena; this is a re-build in SimPy,
so results are close to, not identical with, the paper. Assumptions we had to make are marked ASSUMPTION.

Time unit: minutes. Clock 0 = 08:00. One run = one weekday, 08:00-20:00, starting empty.
Structure (modular, as in the paper): arrivals -> triage and registration -> physician assessment.
"""
import numpy as np
import simpy

# ------------------------------------------------------------------ 1. INPUTS (one place)
DEFAULTS = dict(
    arrival_mean={"Mon": 7.0, "Tue": 9.5, "Wed": 10.0, "Thu": 10.0, "Fri": 10.0},  # EXPO, min between arrivals
    second_visit={"Mon": (10, 12, 15), "Tue": (8, 10, 12),
                  "Wed": (6, 7.5, 9), "Thu": (6, 7.5, 9), "Fri": (6, 7.5, 9)},    # TRIA(min, mode, max)
    triage_mean=6,               # POIS(6)
    registration=(3, 5, 7),      # TRIA
    first_visit=(25, 30, 40),    # TRIA
    lab=(30, 45, 60),            # TRIA
    p_lab=0.23,                  # 23% of patients need lab tests
    code_share={3: 18, 4: 54, 5: 20},   # % of arrivals; codes 1-2 (<7%) left out, as in the paper
    room_ready=0.0,              # ASSUMPTION: T8 (room ready-time) has no distribution in the paper
    priority_by_code=True,       # ASSUMPTION: patients with a lower triage code are seen first (False = first come, first served)
    hold_physician=False,        # ASSUMPTION: physician is released during lab tests (True = keeps waiting for the result)
    rooms=5,                     # 5 of the 8 examination rooms are used
    # Physician shifts as (start_hour, end_hour, number), hours after 08:00 (paper section 2.2):
    # 08-16, 16-24, 10-17, 17-23  ->  1 physician 08-10, then 2 until 20:00
    physicians=[(0, 8, 1), (8, 12, 1), (2, 9, 1), (9, 12, 1)],
    run_length=12 * 60,
)

def tri(rng, p):
    return p[1] if p[0] == p[2] else rng.triangular(*p)   # degenerate (fixed) value allowed for tests

# ------------------------------------------------------------------ 2. RESOURCE WITH SHIFTS
def shift_resource(env, shifts, horizon_h):
    """A priority resource whose capacity follows the shifts.
    Idle capacity is 'blocked' by dummy requests while a physician is off duty.
    ASSUMPTION: a physician who is mid-assessment at the end of a shift finishes it."""
    cuts = sorted({0, horizon_h} | {s for s, e, n in shifts if s < horizon_h} | {min(e, horizon_h) for s, e, n in shifts})
    on = lambda t: sum(n for s, e, n in shifts if s <= t < e)
    segs = [(a, b) for a, b in zip(cuts, cuts[1:]) if b > a]
    cap = max(on((a + b) / 2) for a, b in segs)
    res = simpy.PriorityResource(env, capacity=cap)

    def blocker(a, b):
        yield env.timeout(a * 60)
        with res.request(priority=-99) as r:       # highest priority: takes the unit when it is free
            yield r
            yield env.timeout((b - a) * 60)
    for a, b in segs:
        for _ in range(cap - on((a + b) / 2)):
            env.process(blocker(a, b))
    return res

# ------------------------------------------------------------------ 3. MODEL
def run_day(day, seed, **overrides):
    P = {**DEFAULTS, **overrides}
    rng = np.random.default_rng(seed)               # one seeded stream: runs can be repeated exactly
    env = simpy.Environment()
    triage = simpy.Resource(env, 1)                 # one triage nurse on duty at a time
    registration = simpy.Resource(env, 1)           # one registration nurse on duty at a time
    rooms = simpy.PriorityResource(env, P["rooms"])
    physicians = shift_resource(env, P["physicians"], P["run_length"] / 60)
    codes = list(P["code_share"]); probs = np.array(list(P["code_share"].values())) / sum(P["code_share"].values())
    log = []                                        # one record per patient who leaves the ED
    arrived = [0]                                   # number of patients who arrived

    def patient(pid):
        code = int(rng.choice(codes, p=probs))
        arrive = env.now
        # --- module 2: triage and registration
        with triage.request() as r:
            yield r; t_triage = env.now
            yield env.timeout(rng.poisson(P["triage_mean"]))
        t_triage_end = env.now
        with registration.request() as r:
            yield r; t_reg = env.now
            yield env.timeout(tri(rng, P["registration"]))
        t_reg_end = env.now
        # --- module 3: physician assessment (needs a room AND a physician; lower code number = higher priority)
        with rooms.request(priority=code if P["priority_by_code"] else 0) as room:
            yield room; room_start = env.now
            phys = physicians.request(priority=code if P["priority_by_code"] else 0)
            yield phys; t_phys = env.now
            yield env.timeout(tri(rng, P["first_visit"]))
            lab = rng.random() < P["p_lab"]
            if lab:                                 # patient keeps the room
                if not P["hold_physician"]:
                    physicians.release(phys)
                yield env.timeout(tri(rng, P["lab"]))
                if not P["hold_physician"]:
                    phys = physicians.request(priority=-1)      # second assessment goes first
                    yield phys
                yield env.timeout(tri(rng, P["second_visit"][day]))
            physicians.release(phys)
            yield env.timeout(P["room_ready"])
            room_end = env.now
        log.append(dict(pid=pid, code=code, lab=lab, arrive=arrive,
                        T1=t_triage - arrive, T2=t_reg - t_triage_end, T3=t_phys - t_reg_end,
                        T4=room_end - t_phys, sojourn=room_end - arrive,
                        room_start=room_start, room_end=room_end))

    def arrivals():                                  # module 1: patient arrivals
        pid = 0
        while True:
            yield env.timeout(rng.exponential(P["arrival_mean"][day]))
            env.process(patient(pid)); pid += 1; arrived[0] = pid

    env.process(arrivals())
    env.run(until=P["run_length"])
    P["n_arrivals"] = arrived[0]
    return log, P

# ------------------------------------------------------------------ 4. OUTPUT
def summarise(log, P):
    """Averages for one run. Only patients who have left the ED by 20:00 are counted."""
    f = lambda k: float(np.mean([p[k] for p in log])) if log else float("nan")
    busy = sum(min(p["room_end"], P["run_length"]) - p["room_start"] for p in log)
    return dict(T1=f("T1"), T2=f("T2"), T3=f("T3"), T4=f("T4"), sojourn=f("sojourn"),
                treated=len(log), room_use=busy / (P["rooms"] * P["run_length"]))

def replicate(day, n=10, seed0=1, **overrides):
    """n independent replications (seeds seed0 ... seed0+n-1) -> list of summaries"""
    return [summarise(*run_day(day, seed0 + i, **overrides)) for i in range(n)]

def mean_sd(reps, key):
    x = np.array([r[key] for r in reps]); return x.mean(), x.std(ddof=1)

if __name__ == "__main__":
    for d in ["Mon", "Tue", "Wed", "Thu", "Fri"]:
        reps = replicate(d)
        print(d, {k: round(mean_sd(reps, k)[0], 1) for k in ["T1", "T2", "T3", "T4", "treated"]})
