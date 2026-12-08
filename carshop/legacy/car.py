import numpy as np
import simpy

class GlobalRegistry:
    runs : list[RunEntry] = []
    days : list[DayEntry] = []

class RunEntry:
    def __init__(self, id, day) -> None:
        self.id = id
        self.day = day
        self.satisfied = []
        self.unsatisfied = []
        self.no_shows = []
        self.lyft_usage = []

class DayEntry:
    def __init__(self,day) -> None:
        self.day = day
        self.number_of_runs = 0.0
        self.average_wait_time = 0.0
        self.average_delay = 0.0
        self.average_lyft_usage = []
        self.total_cars = 0
        self.total_delays = 0
        self.no_shows = 0
        self.bookings = 0
        self.run_wait_times = []
        self.booking_ratio = []


class WorkStation:
    """
        This Object manages the resources in the system and starts the simulation itself,
        attributes include
        the environment,
        how many lyfts are for bookings,
        how many lyfts are for random customers,
        the current car number(static)
    """
    current_car_id = 1
    def __init__(self, env: simpy.Environment, booked_capacity, random_capacity = 0) -> None:
        self.env = env
        self.random_capacity = random_capacity

        self.last_idle = 0
        self.lyfts_for_booked:list[simpy.PriorityResource] = [simpy.PriorityResource(env, 1) for _ in range(booked_capacity)]
        self.booked_usage = [0 for _ in range(booked_capacity)]
        if random_capacity > 0:
            self.lyfts_for_random:list[simpy.PriorityResource] = [simpy.PriorityResource(env, 1) for _ in range(random_capacity)]
            self.walkin_usage = [0 for _ in range(random_capacity)]

        WorkStation.current_car_id = 0

    def request(self, booked, priority): # request access to a lyft
        min_line_length = np.inf
        min_line = 0
        if self.random_capacity > 0:
            for i,lyft in enumerate(self.lyfts_for_booked if booked else self.lyfts_for_random):
                if lyft.count >= lyft.capacity:
                    if min_line_length > len(lyft.queue):
                        min_line_length = len(lyft.queue)
                        min_line = i
                        continue
                else:
                        return (i,lyft.request())

            return (min_line, self.lyfts_for_booked[min_line].request() if booked else self.lyfts_for_random[min_line].request())

        else:
            for i,lyft in enumerate(self.lyfts_for_booked):
                if lyft.count >= lyft.capacity:
                    if min_line_length > len(lyft.queue):
                        min_line_length = len(lyft.queue)
                        min_line = i
                        continue
                else:
                    return (i,lyft.request(priority))

            return (min_line, self.lyfts_for_booked[min_line].request(priority))

    def release(self, lyft_index, req, service_duration, booked = False):
        if self.random_capacity > 0 and not booked:
            self.lyfts_for_random[lyft_index].release(req)
            self.walkin_usage[lyft_index] += service_duration
        else:
            self.lyfts_for_booked[lyft_index].release(req)
            self.booked_usage[lyft_index] += service_duration

    def run_day(self, day, seed, settings):
        #Run a singular day of customers coming through
        rng = np.random.default_rng(seed)

        # Number of bookings for the day
        number_of_bookings = rng.poisson(settings["Average Bookings"])

        # The arrival times of customers that have a booking
        booking_times = np.sort(rng.uniform(0,settings["Run Length"],number_of_bookings))

        current_run = RunEntry(seed, day) # for logging the data that cars fill

        #Start two processes one to handle the arrival of customers with bookings and another for random customers
        self.env.process(self.booked_arrival(booking_times, rng, current_run, settings))
        if not settings["No Randoms"]:
            self.env.process(self.unbooked_arrival(day, rng, current_run, settings))

        return current_run


    def booked_arrival(self,booking_times, rng, log, settings):
        for i,arrival_time in enumerate(booking_times): 
            #for every arrival time wait first for the amount of time it took for them to arrive
            yield self.env.timeout(arrival_time - self.env.now)

            #new car arrived, create a new car object
            new_arrival = Car(self.env, log, self, WorkStation.current_car_id, settings, rng, True)
            WorkStation.current_car_id += 1

            #start either waiting for a lyft or getting serviced
            self.env.process(new_arrival.start_service())

    def unbooked_arrival(self, day, rng, log, settings):
        while True:
            #Random arrival times with an exponential distribution
            yield self.env.timeout(rng.exponential(settings["Random Car Arrival AVG"][day]))

            #Random car arrives create new Car object
            new_arrival = Car(self.env, log, self, WorkStation.current_car_id, settings, rng)
            WorkStation.current_car_id += 1

            #start either waiting for a lyft or getting serviced
            self.env.process(new_arrival.start_service())

class Car:
    """
        The Object responsible for the entities that go through the system, being the customers cars
        attributes include their 
            ID, 
            the logger(run),
            environment,
            global settings,
            the numpy rng,
            whether or not they have a booking,
            if they show up to the booking or not if they have,
            type of service 1 for tire change 0 for tire swap,
            and the managing resource the station
    """
    def __init__(self, env: simpy.Environment, run, station: WorkStation, ID, car_settings, rng: np.random.Generator, booking = False) -> None:
        self.id = ID
        self.run = run 
        self.env = env
        self.settings = car_settings
        self.no_show = rng.binomial(1, car_settings["No Show Probability"], size = None) if booking else 0

        late = rng.binomial(1, car_settings["Late Probability"], size=None)
        self.delay = rng.triangular(1,5,15) if late else 0
        self.patience = rng.uniform(car_settings["Driver Patience"][0], car_settings["Driver Patience"][1])

        self.has_booking = booking
        self.priority = 0 if self.has_booking else 1

        self.tire_change = rng.binomial(1, car_settings["Tire Change Prob"], size = None)
        self.station = station
        
    def start_service(self):
        if self.has_booking and self.no_show: 
            # car didn't show up to it's booked time log it and exit
            self.run.no_shows.append({
                "CarID": self.id,
                "Wait Time":0,
                "Exit Time":0,
                "Service Type": "N/A",
                "Booking": "Booked" if self.has_booking else "Not Booked"
            })
            return


        i,req = self.station.request(self.has_booking, self.priority)

        yield self.env.timeout(self.delay)# Customer coming late 0 if they are not

        if self.delay >= 15:
            self.station.release(i, req, 0.0, self.has_booking)
            self.priority = 1
            i,req = self.station.request(self.has_booking, self.priority)

        request_start = self.env.now #Time when the car requested the lyft

        # If you have a booking you don't leave even when waiting
        # other wise you will leave after a certain amount of time
        if self.has_booking:
            result = yield req 
        else:
            result = yield req | self.env.timeout(self.patience)

        request_finished = self.env.now #Time when service started

        service_time = 15 if self.tire_change else 30

        if req.triggered:
            yield self.env.timeout(service_time)

            service_satisfied = self.env.now #Time when service finished

            self.station.release(i, req, service_time, self.has_booking)

            # Finished service so log it and exit
            self.run.satisfied.append({
                "CarID":self.id, 
                "Wait Time": request_finished - request_start,
                "Exit Time": service_satisfied - request_start,
                "Service Type": "Tire Change" if self.tire_change else "Tire Swap",
                "Booking": "Booked" if self.has_booking else "Not Booked",
                "Delay": self.delay
            })

        else:
            # Impacient and leave log it and exit
            if not req.cancel():
                self.station.release(i, req, 0.0, self.has_booking)

            self.run.unsatisfied.append({
                "CarID":self.id,
                "Wait Time": request_finished - request_start,
                "Exit Time": request_finished - request_start,
                "Service Type": "Tire Change" if self.tire_change else "Tire Swap",
                "Booking": "Booked" if self.has_booking else "Not Booked"
            })
        
