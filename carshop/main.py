import simpy
import car

SETTINGS = {
    "Seed":1, #initial seed
    "Random Car Arrival AVG": {"Mon": 30.0, "Tue": 40.0, "Wed": 30.0, "Thu": 35.0, "Fri": 25.0}, #Min between arivals on average
    "No Show Probability": 0.01, #Probability Of A Booked Customer Not Showing Up
    "Late Probability": 0.02,
    "Tire Change Prob": 0.2, #Probability Of Needing A Tire Change
    "Driver Patience": [10,30], #In Minutes Min/Max
    "Average Bookings": 15, #Average Amount Of Bookings Each Day
    "Run Length": 9*60, #How Long The Simulation Should Run In Minutes
    "No Randoms": False,#True if no random cars show up False if they do
    "Number Of Booked Lyfts": 3
}

def simulate(day, n = 10, seed0 = 1):
    #Simulate this "day" n times and record the result

    for i in range(n):
        #Create a new environment and station every time
        env = simpy.Environment()
        station = car.WorkStation(env,SETTINGS["Number Of Booked Lyfts"])
        current_run = station.run_day(day, seed0 + i, SETTINGS)
        env.run(until=SETTINGS["Run Length"])
        all_busy_times = station.booked_usage + (station.walkin_usage if station.random_capacity > 0 else [])
        current_run.lyft_usage = [(t/env.now) * 100 for t in all_busy_times]
        car.GlobalRegistry.runs.append(current_run)

def summarize(data): 
    if len(data) == 0:
        return

    #Summerize the data from one run
    wait_time_sum = 0
    service_time_sum = 0
    booked_wait_time = 0
    unbooked_wait_time = 0

    amount_of_delays = 0
    total_delays = 0

    count = 0
    bookings = 0
    randoms = 0

    for i in data:
        if i["Booking"] == "Booked":
            booked_wait_time += i["Wait Time"]
            bookings += 1
        else:
            unbooked_wait_time += i["Wait Time"]
            randoms += 1

        if "Delay" in i:
            delay = i["Delay"]
            amount_of_delays += 1 if delay > 0 else 0
            total_delays += delay

        wait_time_sum += i["Wait Time"]
        service_time_sum += i["Exit Time"]
        count += 1

    wait_time = wait_time_sum / count
    service_time = service_time_sum / count
    print(f"\tAverage Wait Time: {wait_time: .2f}\
    \n\tAverage Service Time: {service_time: .2f}\n")


    if bookings > 0:
        wait_time = booked_wait_time / bookings
        print("Booked Customers:")
        print(f"\tAmount: {bookings}")
        print(f"\tAverage Wait Time: {wait_time}\n")

    if randoms > 0:
        wait_time = unbooked_wait_time / randoms
        print("Walk-in Customers:")
        print(f"\tAmount: {randoms}")
        print(f"\tAverage Wait Time: {wait_time}\n")

    if amount_of_delays > 0:
        print("Delays:")
        print(f"\tAmout: {amount_of_delays}")
        print(f"\tAverage Delay: {total_delays / amount_of_delays: .2f}")
        print(f"\tAverage Delay(incl. no delay){total_delays / bookings: .2f}\n")

if __name__ == "__main__":
    days = ["Mon", "Tue", "Wed", "Thu", "Fri"]

    for day in days:
        simulate(day)

    current_day = 0
    number_of_runs = 0
    wait_time = 0
    for run in car.GlobalRegistry.runs:
        if run.day != days[current_day]:
            current_day += 1
            number_of_runs = 0
            wait_time = 0
        else:
            number_of_runs += 1
            
        print(f"Run:{run.id}\
        \nDay:{run.day}\
        \nSatisfied Customers:{len(run.satisfied)}\
        \nUnsatisfied Customers:{len(run.unsatisfied)}\
        \nNo Shows:{len(run.no_shows)}\n")
        for i,lyft_usage in enumerate(run.lyft_usage):
            print(f"Lyft {i+1} Usage: {lyft_usage:.2f}%")
        print()

        print("Satisfied Customer Data:")
        summarize(run.satisfied)

        print("Unsatisfied Customer Data:")
        summarize(run.unsatisfied)

