import simpy
import car
import numpy as np

SETTINGS = {
    "Seed":1, #initial seed
    "Random Car Arrival AVG": {"Mon": 30.0, "Tue": 40.0, "Wed": 55.0, "Thu": 40.0, "Fri": 15.0}, #Min between arivals on average
    "No Show Probability": 0.20, #Probability Of A Booked Customer Not Showing Up
    "Tire Change Prob": 0.80, #Probability Of Needing A Tire Change
    "Driver Patience": 60, #In Minutes
    "Average Bookings": 10, #Average Amount Of Bookings Each Day
    "Run Length": 12*60 #How Long The Simulation Should Run In Minutes
}

def simulate(day, n = 10, seed0 = 1):
    env = simpy.Environment()
    for i in range(n):
        station = car.WorkStation(env,3,2)
        car.GlobalRegistry.runs.append(station.run_day(day, seed0 + i, SETTINGS))

    env.run(until=SETTINGS["Run Length"])

if __name__ == "__main__":
    for day in ["Mon", "Tue", "Wed", "Thu", "Fri"]:
        simulate(day)

    for run in car.GlobalRegistry.runs:
        print(f"Run:{run.id}\
        \nDay:{run.day}\
        \nSatisfied Customers:{len(run.satisfied)}\
        \nUnsatisfied Customers:{len(run.unsatisfied)}\
        \nNo Shows:{len(run.no_shows)}\n")

