"""
DES model: car workshop with appointments and walk-ins (SimPy).

Research question: how long (T) should a free lift be held for a late/no-show
booked customer before it is given to a waiting walk-in?

Version 1: T is fixed at 15 min and a single day is simulated (no experiments yet).

Time unit: minutes after opening (0 = 8:00, 540 = 17:00).
Run:  python car_workshop_des.py
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import simpy
from types import SimpleNamespace
from scipy.stats import t as student_t
from scipy import stats
from svidsmyndir.svidsmynd1 import *

class Workshop:
    def __init__(self, env):
        self.env = env
        self.free_lifts = NBR_LIFTS          # idle lifts (held lifts still count as free)
        self.reserved_lifts = 0              # active holds: free lifts reserved for late bookings
        self.booked_queue, self.walkin_queue = [], []    # booked queue, walk-in queue (both FIFO)
        self.booked_waits, self.walk_waits = [], []
        self.abandoned = 0
        self.busy_time = 0.0         # lift-minutes busy within opening hours
        self.last_end = 0.0

    # ---- core logic: called after every state change
    def dispatch(self):
        now = self.env.now
        while self.free_lifts > 0:
            if self.booked_queue:                                   # booked have priority
                customer = self.booked_queue.pop(0)
                self.booked_waits.append(now - customer.arrival)
                self._start(customer)
                continue

            waiting = [walkin for walkin in self.walkin_queue if walkin.deadline > now]
            self.abandoned += len(self.walkin_queue) - len(waiting)   # patience ran out
            self.walkin_queue = waiting

            if self.walkin_queue and self.free_lifts - self.reserved_lifts > 0:   # lift not held for a booking
                customer = self.walkin_queue.pop(0)
                self.walk_waits.append(now - customer.arrival)
                self._start(customer)

            else:
                break

    def _start(self, customer):
        self.free_lifts -= 1
        now, duration = self.env.now, SERVICE_TIME[customer.service]
        self.busy_time += max(0.0, min(now + duration, CLOSE) - min(now, CLOSE))
        self.env.process(self._service(duration))

    def _service(self, duration):
        yield self.env.timeout(duration)

        self.free_lifts += 1
        self.last_end = self.env.now
        self.dispatch()

    def _release_claim(self, booking_data):
        if booking_data.claim:
            booking_data.claim = False
            self.reserved_lifts -= 1

    # ---- processes
    def booking(self, booking_data):
        """Booked customer: arrives at appointment_start + deviation (or never)."""
        self.env.process(self._claim(booking_data))
        if booking_data.noshow or booking_data.arrival_deviation > LATE_LIMIT:
            return                                        # no-show / expired booking

        yield self.env.timeout(max(booking_data.appointment_start + booking_data.arrival_deviation, OPEN)) # early arrivals wait for opening

        booking_data.arrived, booking_data.arrival = True, self.env.now
        self._release_claim(booking_data)
        booking_data.evt.succeed()
        self.booked_queue.append(booking_data)
        self.dispatch()

    def _claim(self, booking_data):
        """Hold a lift from appointment_start until appointment_start + T(appointment end) if the customer has not arrived."""
        if TIME <= 0:
            return

        yield self.env.timeout(booking_data.appointment_start)

        if booking_data.arrived:
            return

        booking_data.claim = True
        self.reserved_lifts += 1

        yield booking_data.evt | self.env.timeout(TIME)
        if booking_data.claim:                                       # hold expired -> release lift
            self._release_claim(booking_data)
            self.dispatch()

    def walkin_source(self, walkins):
        for walkin in walkins:
            yield self.env.timeout(walkin["arrival"] - self.env.now)

            customer = SimpleNamespace(
                arrival=self.env.now,
                service=walkin["service"],
                deadline=self.env.now + walkin["patience"]
            )

            self.walkin_queue.append(customer)
            self.dispatch()

def generate_day(rng):
    """All random inputs for one day. Independent of T -> common random numbers."""
    # Bookings
    num_bookings = min(rng.poisson(AVERAGE_BOOKINGS), NUM_SLOTS * NBR_LIFTS)
    free = [NBR_LIFTS] * NUM_SLOTS
    bookings = []

    for _ in range(num_bookings):
        open_slots = [slot for slot in range(NUM_SLOTS) if free[slot] > 0]
        slot = int(rng.choice(open_slots))
        free[slot] -= 1
        bookings.append(dict(
            appointment_start=slot * SLOT_LEN,
            noshow=bool(rng.random() < PROB_NOSHOW),
            arrival_deviation=float(rng.triangular(ARRIVAL_DEVIATION_MIN, ARRIVAL_DEVIATION_MODE, ARRIVAL_DEVIATION_MAX)),
            service=int(rng.random() < PROB_UMFELGUN),
        ))

    walkins = []

    for start, end, mean in WALKIN_PERIODS:
        current_time = start
        while True:
            current_time += rng.exponential(mean)
            if current_time >= end:
                break

            walkins.append(dict(
                arrival=float(current_time),
                service=int(rng.random() < PROB_UMFELGUN),
                patience=float(rng.uniform(PATIENCE_MIN, PATIENCE_MAX)),
            ))

    return dict(bookings=bookings, walkins=walkins)

def run_day(day):
    env = simpy.Environment()
    workshop = Workshop(env)
    for booking in day["bookings"]:
        env.process(workshop.booking(SimpleNamespace(
            **booking, arrived=False, claim=False, arrival=None, evt=env.event())))

    env.process(workshop.walkin_source(day["walkins"]))
    env.run()                                             # until system is empty
    workshop.abandoned += len(workshop.walkin_queue)                              # leftovers can only be expired
    num_walk = len(day["walkins"])
    utilization = workshop.busy_time / (NBR_LIFTS * (CLOSE - OPEN))

    return dict(
        booked_served=len(workshop.booked_waits),
        booked_wait=np.mean(workshop.booked_waits) if workshop.booked_waits else np.nan,
        walkins=num_walk,
        walkin_served=len(workshop.walk_waits),
        walkin_abandon_rate=workshop.abandoned / num_walk if num_walk else np.nan,
        walkin_wait=np.mean(workshop.walk_waits) if workshop.walk_waits else np.nan,
        lift_util=utilization,
        lift_idle=1 - utilization,
        overtime=max(0.0, workshop.last_end - CLOSE),
    )


def mean_ci_95(series):
    s = series.dropna().to_numpy(dtype=float)
    n = len(s)
    mean = float(np.mean(s))

    if n < 2:
        return mean, np.nan, np.nan, n
    sd = float(np.std(s, ddof=1))
    se = sd / np.sqrt(n)
    t_crit = get_t_crit(n - 1)
    half_width = t_crit * se
    return mean, mean - half_width, mean + half_width, n

# ------------------------------------------------------------------------ run
if __name__ == "__main__":
    records = []

    for i in range(REPITITIONS):
        day = generate_day(np.random.default_rng(SEED + i))
        results = run_day(day)
        records.append(results)

        print(f"Simulating one day: {len(day['bookings'])} bookings, "
              f"{len(day['walkins'])} walk-ins, T = {TIME} min\n")
        for name, value in results.items():
            print(f"{name:22s} {value:8.3f}")
    metric_specs = [
        ("booked_wait", "-min", "Booked wait (daily mean)"),
        ("walkin_wait", "-min", "Walk-in wait (daily mean)"),
        ("walkin_abandon_rate", "%", "Queue abandon rate (ratio)"),
        ("lift_util", "%", "Lift utilization (ratio)"),
        ("overtime", "-min", "Overtime amount (total)"),
    ]

    df = pd.DataFrame(records)

    fig, axes = plt.subplots(2, 3, figsize=(15, 9))
    axes = axes.ravel()

    for ax, (col, measurement, label) in zip(axes, metric_specs):
        scale = 100.0 if measurement == "%" else 1.0
        data = df[col].dropna().to_numpy(dtype=float) * scale

        (osm, osr), (slope, intercept, r) = stats.probplot(data, dist="norm")

        ax.scatter(osm, osr, s=14, alpha=0.55, color="#1f77b4", edgecolors="none")
        ax.plot(osm, slope * osm + intercept, color="#d62728", linewidth=1.5)
        ax.set_title(f"{label}\n(n={len(data)}, R²={r**2:.3f})", fontsize=10)
        ax.set_xlabel("Theoretical Quantiles", fontsize=8.5)
        ax.set_ylabel(f"Sample Quantiles ({measurement})", fontsize=8.5)
        ax.grid(True, linestyle="--", alpha=0.35)

    # Hide the unused 6th subplot in the 2x3 grid
    axes[-1].axis("off")

    fig.suptitle(f"Normal Q-Q Plots (T = {TIME} min, {REPITITIONS} Replications)",
                 fontsize=13, fontweight="bold")
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    plt.show()


    get_t_crit = lambda dfree: float(student_t.ppf(0.975, df=dfree))

    print("\n--- 95% Confidence Intervals for Mean Wait Times (min) ---")
    for col, measurement, label in metric_specs:
        mean, low, high, n = mean_ci_95(df[col])
        print(f"{label:28s}: {mean*(100 if measurement == "%" else 1) :6.3f}{measurement}  "
              f"[95% CI: {low*(100 if measurement == "%" else 1):6.3f}, {high*(100 if measurement == "%" else 1):6.3f}]"
            f" +-{(mean - low) * (100 if measurement == "%" else 1):6.3f}{measurement}")

