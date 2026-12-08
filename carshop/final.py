import simpy
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

class Settings:
    opening_time=0.0                          # Opnunartími verkstæðisins (kl. 8:00)
    closing_time=540.0                       # Lokunartími verkstæðisins (kl. 17:00)
    number_of_lifts=2                         # Fjöldi lyfta
    service_time={0: (10, 15, 20),     # Verktími í mín, Triangular(min, mode, max):
                  1: (20, 30, 40)}    #   0 = dekkjaskipti, 1 = umfelgun
    prob_umfelgun=0.8                    # Líkur á umfelgun; líkur á dekkjaskiptum = 1 - p_umfelgun
    reservation_len=30                       # Lengd hvers tímahólfs (mín)
    per_lift_reservations=18                        # Fjöldi tímahólfa á dag; eitt pláss á hverja lyftu í hverju hólfi
    average_daily_bookings=15                # Meðalfjöldi bókana á dag (Poisson), hámark n_slots * n_lifts
    prob_noshow=0.02,                     # Líkur á að bókaður viðskiptavinur mæti ekki
    arrival_deviation=(-15, -5, 15)                 # Frávik frá bókuðum tíma, Triangular(min, mode, max);
    late_limit=15                     # Bókun fellur úr gildi ef viðskiptavinur er seinni en þetta
    customer_patience=(10, 30)                 # Þolinmæði óbókaðra, Uniform(min, max) mín
    walkin_periods=[(0, 60, 30), (60, 240, 90), (240, 300, 30), (300, 510, 90)]
                                       # Komur óbókaðra: (byrjun, endir, meðaltími milli koma)
                                       #   8-9 og 12-13: einn á 30 mín fresti, annars á 90 mín fresti
    maximum_wait=15                              # Biðþröskuldur (mín) í grunnsviðsmyndinni
    repetitions=1000                       # Fjöldi hermdra daga (seed 1 til n_reps)

class Shop:
    def __init__(self, claims = 0) -> None:
        self.wait_time = Settings.maximum_wait 
        self.free_lifts = Settings.number_of_lifts
        self.claims = claims
        self.booking_queue: list[Appointment] = []
        self.walkin_queue: list[Appointment] = []
        self.log = []

class Appointment:
    ID = 1
    def __init__(self, kind, arrival_time, service, rng, env, no_show = 0, arrival_deviation = None, patience = None) -> None:
        self.id = Appointment.ID
        Appointment.ID += 1

        self.kind = kind
        self.arrival_time = arrival_time
        self.no_show = no_show
        self.arrival_deviation = arrival_deviation
        self.service  = service
        self.patience = patience
        self.deadline = arrival_time + patience if patience is not None else None
        self.duration = float(rng.triangular(*Settings.service_time[service]))
        self.holding = False
        self.came = env.event()

# ======================================================================
# SLEMBIN INNTÖK: allt sem er slembið er dregið áður en klukkan fer af stað
# ======================================================================
def service_duration(rng, service):
    """Dregur verktíma úr þríhyrningsdreifingu eftir tegund verks (0 = dekkjaskipti, 1 = umfelgun).
    Verktíminn er dreginn fyrirfram, svo hver viðskiptavinur fær sama verktíma fyrir öll T."""
    return float(rng.triangular(Settings.service_time[service]))


def generate_day(rng, env):
    """Myndar öll slembin inntök fyrir einn dag.
    Allt er myndað fyrirfram og er óháð T. Sama fræ gefur því nákvæmlega
    sama dag, sama hvaða gildi T hefur.
    """
    # --- Bókaðir viðskiptavinir
    # Fjöldi bókana er Poisson, en aldrei fleiri en plássin leyfa.
    number_of_bookings = min(rng.poisson(Settings.average_daily_bookings), Settings.per_lift_reservations * Settings.number_of_lifts)
    free = [Settings.number_of_lifts] * Settings.per_lift_reservations       # laus pláss í hverju tímahólfi áður en viðskiptavinir bóka tíma
    bookings: list[Appointment] = []
    for _ in range(number_of_bookings):
        # Hver bókun fær slembið tímahólf af þeim sem eiga enn laust pláss. Við byrjum með öll pláss laus
        open_time_slots = [slot for slot in range(Settings.per_lift_reservations) if free[slot] > 0] # open_slots eru fjöldi lausra tíma í hverju tímaslotti
        time_slot = int(rng.choice(open_time_slots)) # Veljum laust tímaslott af handahófi
        free[time_slot] -= 1 # Fjöldi lausra tíma fyrir tímaslott i lækkar um 1 þegar tími er bókaður í því hólfi

        bookings.append(Appointment(kind="booked",
                        arrival_time=time_slot * Settings.reservation_len,
                        no_show=bool(rng.binomial(1, Settings.prob_noshow)),
                        arrival_deviation=rng.triangular(*Settings.arrival_deviation),
                        service=rng.binomial(1,Settings.prob_umfelgun),
                        rng = rng,
                        env=env))

    # --- Óbókaðir viðskiptavinir
    # Komutíðnin er föst innan hvers tímabils, svo tími milli koma er veldisdreifður með meðaltali tímabilsins.
    Appointment.ID = 1
    walkins = []
    for start, end, mean in Settings.walkin_periods:
        arrival_time = start
        while True:
            arrival_time += rng.exponential(mean)                       # næsta koma
            if arrival_time >= end:                                     # komin út fyrir tímabilið
                break

            walkins.append(Appointment(kind="walkin",
                            arrival_time=arrival_time,
                            service=rng.binomial(1,Settings.prob_umfelgun),
                            patience=rng.uniform(*Settings.customer_patience),
                            rng=rng,
                            env=env))

    return dict(bookings=bookings, walkins=walkins)


# ======================================================================
# LÍKANIÐ
# ======================================================================
# Ástand verkstæðisins er geymt í einum hlut, shop (búinn til í run_once):
#   shop.free    fjöldi lausra lyfta (lyfta sem er haldið telst laus)
#   shop.claims  fjöldi lausra lyfta sem er haldið fyrir bókaða sem eru ekki komnir
#   shop.bq      biðröð bókaðra (FIFO)
#   shop.wq      biðröð óbókaðra (FIFO)
#   shop.log     ein lína fyrir hvern viðskiptavin þegar hann fer

def dispatch(env:simpy.Environment, shop:Shop):
    """Úthlutar lausum lyftum. Kallað er á þetta í hvert sinn sem eitthvað breytist:
    þegar viðskiptavinur kemur, þegar þjónustu lýkur og þegar lyfta losnar þegar bókaður viðskiptavinur er seinni en T."""
    now = env.now
    while shop.free_lifts > 0:
        # 1) Bókaðir hafa forgang og mega nota hvaða lausa lyftu sem er.
        if shop.booking_queue:
            start_service(env, shop, shop.booking_queue.pop(0))
            continue

        # 2) Fjarlægja óbókaða sem eru búnir með þolinmæðina; þeir eru skráðir sem hættir við.
        alive = []
        for walkin in shop.walkin_queue:
            assert(walkin.deadline is not None)
            if walkin.deadline >= now:
                alive.append(walkin)
            else:
                shop.log.append(("abandoned", walkin.id, walkin.arrival_time, None, walkin.deadline))
        shop.walkin_queue = alive

        # 3) Óbókaður fær lyftu aðeins ef til er laus lyfta sem er EKKI haldið fyrir bókun.
        if shop.walkin_queue and shop.free_lifts - shop.claims > 0:
            start_service(env, shop, shop.walkin_queue.pop(0))
        else:
            break


def start_service(env:simpy.Environment, shop:Shop, customer:Appointment):
    """Tekur eina lyftu og ræsir þjónustu fyrir viðskiptavin c."""
    shop.free_lifts -= 1
    env.process(service(env, shop, customer))


def service(env: simpy.Environment, shop:Shop, customer:Appointment):
    """Þjónusta: lyftan er upptekin í verktíma viðskiptavinarins (dreginn í generate_day)."""
    started = env.now
    yield env.timeout(customer.duration)
    shop.log.append((customer.kind, customer.id, customer.arrival_time, started, env.now))   # skráð þegar hann fer
    shop.free_lifts += 1                                             # lyftan losnar
    dispatch(env, shop)                                        # næsti viðskiptavinur


def release_hold(shop:Shop, appointment: Appointment):
    """Hættir að halda lyftu fyrir bókun b (ef henni er haldið)."""
    if appointment.holding:
        appointment.holding = False
        shop.claims -= 1


def hold_lift(env:simpy.Environment, shop: Shop, appointment:Appointment):
    """Biðþröskuldurinn T: ef bókaði viðskiptavinurinn er ekki kominn á bókuðum
    tíma er lyftu haldið fyrir hann í allt að T mínútur."""
    if shop.wait_time <= 0:                       # T = 0: lyftum er aldrei haldið
        return

    yield env.timeout(appointment.arrival_time)             # bíða til bókaðs tíma
    if appointment.came.triggered:                         # hann er þegar kominn, ekkert að halda
        return

    appointment.holding = True
    shop.claims += 1
    yield appointment.came | env.timeout(shop.wait_time)    # bíða þar til hann kemur EÐA T mínútur líða

    if appointment.holding:                            # T liðið og hann ekki kominn:
        release_hold(shop, appointment)             #   lyftan fer til óbókaðra
        dispatch(env, shop)


def booked_customer(env:simpy.Environment, shop:Shop, booking:Appointment):
    """Ferli bókaðs viðskiptavinar."""
    env.process(hold_lift(env, shop, booking))  # haldið á lyftu er sér ferli sem keyrir samhliða
    assert(booking.arrival_deviation is not None)
    if booking.no_show or booking.arrival_deviation > Settings.late_limit:
        return                            # mætir ekki, eða bókunin er fallin úr gildi
    # Komutími = bókaður tími + frávik. Þeir sem koma fyrir opnun bíða til kl. 8.
    yield env.timeout(max(booking.arrival_time + booking.arrival_deviation, Settings.opening_time))
    release_hold(shop, booking)                 # lyftunni þarf ekki lengur að halda
    booking.came.succeed()                      # lætur hold_lift vita að hann sé kominn
    shop.booking_queue.append(booking)                     # fer í biðröð bókaðra
    dispatch(env, shop)


def walkin_arrivals(env:simpy.Environment, shop:Shop , walkins: list[Appointment]):
    """Ferli sem lætur óbókaða viðskiptavini koma á fyrirfram dregnum tímum."""
    for walkin in walkins:
        yield env.timeout(walkin.arrival_time - env.now)        # bíða til næstu komu
        shop.walkin_queue.append(walkin)
        dispatch(env, shop)


def run_once(seed):
    """Hermir einn dag með gefnu seed og biðþröskuldi T. Skilar loggnum."""
    rng = np.random.default_rng(seed)                # eitt seed = einn slembinn dagur
    env = simpy.Environment()
    day = generate_day(rng,env)
    shop = Shop(claims=0)
    for booking in day["bookings"]:
        env.process(booked_customer(env, shop, booking))                      # atburður sem gerist þegar hann kemur

    env.process(walkin_arrivals(env, shop, day["walkins"]))
    env.run()                                        # keyrir þar til kerfið er tómt
    for walkin_customer in shop.walkin_queue:                                # óbókaðir sem eru eftir í röðinni
        shop.log.append(("abandoned", walkin_customer.id, walkin_customer.arrival_time, None, walkin_customer.deadline))  # hættu við
    return shop.log                                  # lína = (tegund, i, kom, byrjaði, fór)


# ======================================================================
# MÆLIKVARÐAR: reiknaðir úr loggnum eftir að deginum lýkur
# ======================================================================
def results(log):
    close = Settings.closing_time 
    booked = [record[3] - record[2] for record in log if record[0] == "booked"]      # biðtími bókaðra
    walk = [record[3] - record[2] for record in log if record[0] == "walkin"]        # biðtími óbókaðra sem fengu þjónustu
    gave_up = [record[4] - record[2] for record in log if record[0] == "abandoned"]  # tími í röð hjá þeim sem hættu við
    served = [record for record in log if record[0] != "abandoned"]             # allir sem fengu þjónustu

    # Nýting: upptekinn lyftutími innan opnunartíma deilt með heildar lyftutíma.
    busy = sum(max(0.0, min(record[4], close) - min(record[3], close)) for record in served)
    util = busy / (Settings.number_of_lifts * (close - Settings.opening_time))
    n_walk = len(walk) + len(gave_up)
    last_end = max((record[4] for record in served), default=0.0)

    return dict(
        booked_served=len(booked),                                   # fjöldi bókaðra sem fengu þjónustu
        booked_wait=np.mean(booked) if booked else np.nan,           # meðalbiðtími bókaðra
        walkins=n_walk,                                              # fjöldi óbókaðra sem komu
        walkin_served=len(walk),                                     # fjöldi óbókaðra sem fengu þjónustu
        walkin_abandon_rate=len(gave_up) / n_walk if n_walk else np.nan,  # hlutfall sem hætti við
        walkin_wait=np.mean(walk) if walk else np.nan,               # meðalbið óbókaðra sem fengu þjónustu
        walkin_wait_all=np.mean(walk + gave_up) if walk + gave_up else np.nan,  # meðalbið allra óbókaðra
        lift_util=util,                                              # nýting lyfta
        lift_idle=1 - util,                                          # hlutfall aðgerðaleysis
        overtime=max(0.0, last_end - close),                         # yfirvinna eftir kl. 17
    )


# ======================================================================
# KEYRSLA: grunnsviðsmynd, 1000 dagar
# ======================================================================
if __name__ == "__main__":
    repetitions = Settings.repetitions
    rows = []
    for k in range(1, repetitions + 1):                        # seed 1, 2, ..., n_reps
        rows.append(results(run_once(k)))         # einn dagur = ein lína
    df = pd.DataFrame(rows)

    mean = df.mean()                                 # meðaltal yfir alla dagana
    half = 1.96 * df.std() / np.sqrt(df.count())     # helmingsbreidd 95% öryggisbils
    print(f"Grunnsviðsmynd: T = {Settings.maximum_wait} mín, {repetitions} dagar (seed 1 til {repetitions})\n")
    print(f"{'':<22}{'meðaltal':>10}{'± 95% CI':>10}")
    for name in df.columns:
        print(f"{name:<22}{mean[name]:>10.3f}{half[name]:>10.3f}")

if __name__ == "__main__":
    repetitions = Settings.repetitions
    rows = []
    for k in range(1, repetitions + 1):                        # seed 1, 2, ..., n_reps
        rows.append(results(run_once(k)))         # einn dagur = ein lína
    df = pd.DataFrame(rows)

    mean = df.mean()                                 # meðaltal yfir alla dagana
    half = 1.96 * df.std() / np.sqrt(df.count())     # helmingsbreidd 95% öryggisbils
    print(f"Grunnsviðsmynd: T = {Settings.maximum_wait} mín, {repetitions} dagar (seed 1 til {repetitions})\n")
    print(f"{'':<22}{'meðaltal':>10}{'± 95% CI':>10}")
    for name in df.columns:
        print(f"{name:<22}{mean[name]:>10.3f}{half[name]:>10.3f}")

    # ------------------------------------------------------------------
    # Samanburður á biðþröskuldum: sömu dagar (seed 1 til n) fyrir öll T
    # ------------------------------------------------------------------
    T_values = list(range(0, 16))                    # T = 0, 1, ..., 15 mín
    rows = []
    for k in range(1, repetitions + 1):                        # seed 1, 2, ..., n_reps
        for T_k in T_values:                         # sami dagur (seed k) fyrir öll T
            Settings.maximum_wait = T_k
            rows.append(dict(T=T_k, rep=k, **results(run_once(k))))
    df_T = pd.DataFrame(rows)

    cols = ["booked_wait", "walkin_abandon_rate", "walkin_wait",
            "walkin_wait_all", "lift_util"]
    g = df_T.groupby("T")[cols]
    half_T = 1.96 * g.std() / np.sqrt(g.count())     # helmingsbreidd 95% öryggisbils
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", None)
    print(f"\nMeðaltal eftir T ({repetitions} dagar, seed 1 til {repetitions}):")
    print(g.mean().round(3))
    print("\n95% öryggisbil (±):")
    print(half_T.round(3))    


    # GRAF: allir biðþröskuldar T = 0-15, meðaltal og 95% öryggisbil

    T_SWEEP = list(range(0, 16))     # T sem eru borin saman
    Y_PAD = 0.4                      # aukabil á y-ás (0.1 = þröngt, 1.0 = mikið útzoomað)
    FONT_SIZE = 15                   # leturstærð á öllum texta í grafinu
    plt.rcParams.update({"font.size": FONT_SIZE, "axes.labelsize": FONT_SIZE,
                         "xtick.labelsize": FONT_SIZE, "ytick.labelsize": FONT_SIZE,
                         "axes.titlesize": FONT_SIZE + 1, "figure.titlesize": FONT_SIZE + 3})

    # Sömu dagar (seed 1 til n) fyrir öll T
    rows = []
    for T_k in T_values:
        for k in range(1, repetitions + 1):
            Settings.maximum_wait = T_k
            rows.append({"T":T_k, **results(run_once(k))})

    g = pd.DataFrame(rows).groupby("T")
    mean_T = g.mean()
    half_T = 1.96 * g.std() / np.sqrt(g.count())     # helmingsbreidd 95% öryggisbils

    # (dálkur, titill, eining, margfaldari: 100 breytir hlutfalli í %)
    panels = [("booked_wait",         "Bið viðskiptavina með tímabókun",         "mínútur", 1),
              ("walkin_wait_all",     "Bið allra viðskiptavina\nán tímabókunar", "mínútur", 1),
              ("walkin_abandon_rate", "Brottfall viðskiptavina\nán tímabókunar", "%",      100),
              ("lift_util",           "Nýting lyfta",                            "%",      100)]
    colors = plt.cm.GnBu(np.linspace(0.25, 0.85, len(T_SWEEP)))   # ljóst = lágt T, dökkt = hátt T

    fig, axes = plt.subplots(2, 2, figsize=(13, 10))
    for ax, (col, name, unit, scale) in zip(axes.flat, panels):
        m = mean_T[col].to_numpy() * scale
        h = half_T[col].to_numpy() * scale
        ax.plot(T_SWEEP, m, color="#bbbbbb", linewidth=1, zorder=1)
        ax.errorbar(T_SWEEP, m, yerr=h, fmt="none", ecolor="#555555",
                    elinewidth=1.1, capsize=4, zorder=2)
        ax.scatter(T_SWEEP, m, s=70, color=colors, edgecolor="#555555", linewidth=0.8, zorder=3)
        lo, hi = (m - h).min(), (m + h).max()
        pad = max((hi - lo) * Y_PAD, 1e-9)
        ax.set(ylim=(lo - pad, hi + pad), xlim=(T_SWEEP[0] - 0.7, T_SWEEP[-1] + 0.7),
               xticks=T_SWEEP, title=name, xlabel="Biðþröskuldur T [mín]", ylabel=unit)
        ax.grid(axis="y", alpha=0.3)
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle(f"Mælikvarðar fyrir T = {T_SWEEP[0]}-{T_SWEEP[-1]} mín\n"
                 f"meðaltal og 95% öryggisbil ({repetitions} dagar)")
    fig.tight_layout()
    plt.show()
