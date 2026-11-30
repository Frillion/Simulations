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
    current_car_id = 1
    def __init__(self, env: simpy.Environment, booked_capacity, random_capacity) -> None:
        self.env = env
        self.lyfts_for_booked = simpy.Resource(env, booked_capacity)
        self.lyfts_for_random = simpy.Resource(env, random_capacity)
        WorkStation.current_car_id = 0

    def request(self, booked):
        return self.lyfts_for_booked.request() if booked else self.lyfts_for_random.request()

    def run_day(self, day, seed, settings):
        rng = np.random.default_rng(seed)

        number_of_bookings = rng.poisson(settings["Average Bookings"])
        booking_times = np.sort(rng.uniform(0,settings["Run Length"],number_of_bookings))

        current_run = RegistryEntry(seed, day)

        self.env.process(self.booked_arrival(booking_times, rng, current_run, settings))
        self.env.process(self.unbooked_arrival(day, rng, current_run, settings))

        return current_run


    def booked_arrival(self,booking_times, rng, log, settings):
        for i,arrival_time in enumerate(booking_times):
            yield self.env.timeout(arrival_time - self.env.now)
            new_arrival = Car(self.env, log, self, WorkStation.current_car_id, settings, rng, True)
            WorkStation.current_car_id += 1
            self.env.process(new_arrival.start_service())

    def unbooked_arrival(self, day, rng, log, settings):
        while True:
            yield self.env.timeout(rng.exponential(settings["Random Car Arrival AVG"][day]))
            new_arrival = Car(self.env, log, self, WorkStation.current_car_id, settings, rng)
            WorkStation.current_car_id += 1
            self.env.process(new_arrival.start_service())

class Car:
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
            self.run.no_shows.append({
                "CarID": self.id,
                "Wait Time":0,
                "Exit Time":0,
                "Service Type": "N/A",
                "Booking": "Booked" if self.has_booking else "Not Booked"
            })
            return

        with self.station.request(self.has_booking) as req:
            print(f"Car ID {self.id} Requesting A Lyft")

            request_start = self.env.now #Time when the car requested the lyft
            if self.has_booking:
                result = yield req 
            else:
                result = yield req | self.env.timeout(self.settings["Driver Patience"])

            request_finished = self.env.now #Time when service started

            if req.triggered:
                if self.has_booking:
                    print(f"Booked Car Entered Service At Minute {self.env.now}")
                else:
                    print(f"Unbooked Car Entered Service At Minute {self.env.now}")

                if self.tire_change:
                    print("Service Performed: Tire Change\nTakes 15 minutes")
                    yield self.env.timeout(15)

                else:
                    print("Service Performed: Tire Swap\nTakes 30 minutes")
                    yield self.env.timeout(30)

                service_satisfied = self.env.now #Time when service finished

                self.run.satisfied.append({
                    "CarID":self.id, 
                    "Wait Time": request_finished - request_start,
                    "Exit Time": service_satisfied - request_start,
                    "Service Type": "Tire Change" if self.tire_change else "Tire Swap",
                    "Booking": "Booked" if self.has_booking else "Not Booked"
                })

            else:
                self.run.unsatisfied.append({
                    "CarID":self.id,
                    "Wait Time": request_finished - request_start,
                    "Exit Time": request_finished - request_start,
                    "Service Type": "Tire Change" if self.tire_change else "Tire Swap",
                    "Booking": "Booked" if self.has_booking else "Not Booked"
                })
