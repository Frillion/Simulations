REPITITIONS = 1000
OPEN, CLOSE = 0.0, 540.0
NBR_LIFTS = 2
SERVICE_TIME = {0: 15.0, 1: 30.0}        # 0 = dekkjaskipti, 1 = umfelgun
PROB_UMFELGUN = 0.80
SLOT_LEN, NUM_SLOTS  = 30, 18 # 8:00-17:00, 2 bookings per slot
AVERAGE_BOOKINGS = 15                     # Poisson, capped at N_SLOTS
PROB_NOSHOW = 0.02
ARRIVAL_DEVIATION_MIN, ARRIVAL_DEVIATION_MODE, ARRIVAL_DEVIATION_MAX = -10, 2, 15  # Triangular arrival deviation (neg = early)
LATE_LIMIT = 15                          # booking lost if later than this

PATIENCE_MIN, PATIENCE_MAX = 10, 30      # walk-in patience, Uniform

# (start, end, mean inter-arrival time) of walk-in arrivals
WALKIN_PERIODS = [(0, 60, 30), (60, 240, 90), (240, 300, 30), (300, 540, 90)]

TIME = 15                                   # hold time (min), fixed in version 1
SEED = 12345
