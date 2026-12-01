import simpy
import car

SETTINGS = {
    "Seed":1, #initial seed
    "Random Car Arrival AVG": {"Mon": 1.0, "Tue": 1.0, "Wed": 1.0, "Thu": 1.0, "Fri": 1.0}, #Min between arivals on average
    "No Show Probability": 0.2, #Probability Of A Booked Customer Not Showing Up
    "Tire Change Prob": 0.80, #Probability Of Needing A Tire Change
    "Driver Patience": 60 * 9, #In Minutes
    "Average Bookings": 1200, #Average Amount Of Bookings Each Day
    "Run Length": 9*60 #How Long The Simulation Should Run In Minutes
}

def simulate(day, n = 10, seed0 = 1):
    #Simulate this "day" n times and record the result
    for i in range(n):
        #Create a new environment and station every time
        env = simpy.Environment()
        station = car.WorkStation(env,5)
        car.GlobalRegistry.runs.append(station.run_day(day, seed0 + i, SETTINGS))
        env.run(until=SETTINGS["Run Length"])

def summarize(data): 
    if len(data) == 0:
        return

    #Summerize the data from one run
    wait_time_sum = 0
    service_time_sum = 0
    count = 0
    for i in data:
        wait_time_sum += i["Wait Time"]
        service_time_sum += i["Exit Time"]
        count += 1

    print(f"\tAverage Wait Time: {wait_time_sum / count}\n\tAverage Service Time: {service_time_sum / count}\n")

if __name__ == "__main__":
    for day in ["Mon", "Tue", "Wed", "Thu", "Fri"]:
        simulate(day)

    for run in car.GlobalRegistry.runs:
        print(f"Run:{run.id}\
        \nDay:{run.day}\
        \nSatisfied Customers:{len(run.satisfied)}\
        \nUnsatisfied Customers:{len(run.unsatisfied)}\
        \nNo Shows:{len(run.no_shows)}\n")

        print("Satisfied Customer Data:\n")
        summarize(run.satisfied)

        print("Unsatisfied Customer Data:\n")
        summarize(run.unsatisfied)

