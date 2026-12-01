import numpy as np
import simpy

class GlobalRegistry:
    runs : list[RegistryEntry] = []

class RegistryEntry:
    def __init__(self, id, day) -> None:
        self.id = id
        self.day = day
        self.satisfied = []
        self.unsatisfied = []
        self.no_shows = []
        pass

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
        self.lyfts_for_booked = simpy.PriorityResource(env, booked_capacity)
        if random_capacity > 0:
            self.lyfts_for_random = simpy.Resource(env, random_capacity)
        WorkStation.current_car_id = 0

    def request(self, booked): # request access to a lyft
        if self.random_capacity:
            return self.lyfts_for_booked.request() if booked else self.lyfts_for_random.request()
        else:
            return self.lyfts_for_booked.request(0 if booked else 1)

    def run_day(self, day, seed, settings):
        #Run a singular day of customers coming through
        rng = np.random.default_rng(seed)

        # Number of bookings for the day
        number_of_bookings = rng.poisson(settings["Average Bookings"])

        # The arrival times of customers that have a booking
        booking_times = np.sort(rng.uniform(0,settings["Run Length"],number_of_bookings))

        current_run = RegistryEntry(seed, day) # for logging the data that cars fill

        #Start two processes one to handle the arrival of customers with bookings and another for random customers
        self.env.process(self.booked_arrival(booking_times, rng, current_run, settings))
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
    def __init__(self, env: simpy.Environment, run, station: WorkStation, ID, car_settings, rng, booking = False) -> None:
        self.id = ID
        self.run = run 
        self.env = env
        self.settings = car_settings
        self.has_booking = booking
        self.no_show = rng.binomial(1, car_settings["No Show Probability"], size = None) if self.has_booking else 0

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

        with self.station.request(self.has_booking) as req:
            request_start = self.env.now #Time when the car requested the lyft

            # If you have a booking you don't leave even when waiting
            # other wise you will leave after a certain amount of time
            if self.has_booking:
                result = yield req 
            else:
                result = yield req | self.env.timeout(self.settings["Driver Patience"])

            request_finished = self.env.now #Time when service started

            if req.triggered:
                if self.tire_change:
                    yield self.env.timeout(15) # Tire Change Takes 15 minutes

                else:
                    yield self.env.timeout(30) # Tire Swap Takes 30 minutes

                service_satisfied = self.env.now #Time when service finished

                # Finished service so log it and exit
                self.run.satisfied.append({
                    "CarID":self.id, 
                    "Wait Time": request_finished - request_start,
                    "Exit Time": service_satisfied - request_start,
                    "Service Type": "Tire Change" if self.tire_change else "Tire Swap",
                    "Booking": "Booked" if self.has_booking else "Not Booked"
                })

            else:
                # Impacient and leave log it and exit
                self.run.unsatisfied.append({
                    "CarID":self.id,
                    "Wait Time": request_finished - request_start,
                    "Exit Time": request_finished - request_start,
                    "Service Type": "Tire Change" if self.tire_change else "Tire Swap",
                    "Booking": "Booked" if self.has_booking else "Not Booked"
                })
