import simpy
import matplotlib.pyplot as plt
from functools import reduce
import numpy as np
import car
import helpers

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
    "Number Of Runs": 10,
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

def process(run_entires: list[car.RunEntry]) -> car.DayEntry:
    result = car.DayEntry(run_entires[0].day)
    wait_time = 0.0
    average_wait_time = 0.0
    
    delay = 0.0
    average_delay = 0.0

    lyft_usage = [0.0 for _ in range(SETTINGS["Number Of Booked Lyfts"])]

    runs_with_delay = 0

    for run in run_entires:
        if len(run.satisfied) + len(run.unsatisfied) == 0:
            continue

        wait_time = reduce(lambda x, y: x + y["Wait Time"], run.satisfied, 0)
        wait_time += reduce(lambda x, y: x + y["Wait Time"], run.unsatisfied, 0)

        total_cars =  len(run.unsatisfied) + len(run.satisfied) + len(run.no_shows)
        result.total_cars += total_cars

        bookings =  len(list(filter(lambda x: x["Booking"] == "Booked", run.satisfied)))

        if total_cars > 0:
            result.booking_ratio.append(bookings / total_cars * 100)

        result.bookings += bookings

        delay = reduce(lambda x, y: x + y["Delay"], run.satisfied, 0)
        result.total_delays += len(list(filter(lambda x: x["Delay"] > 0, run.satisfied)))
        amount_of_show_ups = (len(run.unsatisfied) + len(run.unsatisfied))

        if amount_of_show_ups > 0:
            average_wait_time += wait_time / amount_of_show_ups
            result.run_wait_times.append(wait_time / amount_of_show_ups)
        else:
            result.run_wait_times.append(0.0)

        result.no_shows += len(run.no_shows)

        if result.total_delays > 0:
            runs_with_delay += 1
            average_delay += delay / result.total_delays

        for i in range(len(run.lyft_usage)):
            lyft_usage[i] += run.lyft_usage[i]

    lyft_usage = [i / SETTINGS["Number Of Runs"] for i in lyft_usage]
    if runs_with_delay > 0:
        average_delay /= runs_with_delay

    average_wait_time /= SETTINGS["Number Of Runs"]

    result.number_of_runs = SETTINGS["Number Of Runs"]
    result.average_wait_time = average_wait_time
    result.average_delay = average_delay
    result.average_lyft_usage = lyft_usage

    return result

if __name__ == "__main__":
    days = ["Mon", "Tue", "Wed", "Thu", "Fri"]

    for day in days:
        simulate(day, SETTINGS["Number Of Runs"])

    for day in days:
        result = process([i for i in car.GlobalRegistry.runs if i.day == day])
        car.GlobalRegistry.days.append(result)

    for run in car.GlobalRegistry.runs:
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

    for entry in car.GlobalRegistry.days:
        print(entry.day)
        print(f"Number Of Runs:{entry.number_of_runs}")
        print(f"Average Wait Time: {entry.average_wait_time: .2f}")
        print(f"Avarage Delay Length: {entry.average_delay: .2f}")
        print(f"Delay Ratio: {entry.total_delays / entry.total_cars * 100: .2f}%")
        print(f"No Show Ratio: {entry.no_shows / entry.total_cars * 100: .2f}%")

        for i,usage in enumerate(entry.average_lyft_usage):
            print(f"Lyft {i}: {usage: .2f}%")

        print()

    day_names = [entry.day for entry in car.GlobalRegistry.days]
    x = np.arange(len(day_names))

    # 1. Lyft Utilization (%) — Grouped Bar
    usage_matrix = np.array([entry.average_lyft_usage for entry in car.GlobalRegistry.days])
    num_lyfts = usage_matrix.shape[1]
    width = 0.8 / num_lyfts

    fig, ax = plt.subplots(figsize=(9, 4.5))
    for i in range(num_lyfts):
        offset = (i - (num_lyfts - 1) / 2) * width
        bars = ax.bar(x + offset, usage_matrix[:, i], width, label=f'Lyft {i + 1}')
        ax.bar_label(bars, fmt='%.1f%%', padding=2, fontsize=8)

    ax.set_xticks(x)
    ax.set_xticklabels(day_names)
    ax.set_ylim(0, 105)
    ax.set_ylabel('Utilization (%)')
    ax.set_title('Average Lyft Utilization by Day')
    ax.legend()
    plt.tight_layout()
    plt.show()

    # 2. Average Wait Time (Minutes)
    helpers.plot_single_metric(
        [entry.average_wait_time for entry in car.GlobalRegistry.days],
        day_names,
        title='Average Customer Wait Time by Day',
        ylabel='Minutes',
        color='#4C72B0'
    )

    # 3. Average Arrival Delay (Minutes)
    helpers.plot_single_metric(
        [entry.average_delay for entry in car.GlobalRegistry.days],
        day_names,
        title='Average Customer Arrival Delay by Day',
        ylabel='Minutes',
        color='#DD8452'
    )

    # 4. Total Cars
    helpers.plot_single_metric(
        [entry.total_cars for entry in car.GlobalRegistry.days],
        day_names,
        title='Total Cars by Day',
        ylabel='Number of Cars',
        color='#55A868',
        fmt='%.1f'
    )

    # 5. Total Delays (Count of Late Arrivals)
    helpers.plot_single_metric(
        [entry.total_delays for entry in car.GlobalRegistry.days],
        day_names,
        title='Late Arrivals by Day',
        ylabel='Number of Late Cars',
        color='#C44E52',
        fmt='%.1f'
    )

    # 6. No-Shows
    helpers.plot_single_metric(
        [entry.no_shows for entry in car.GlobalRegistry.days],
        day_names,
        title='No-Shows by Day',
        ylabel='Number of No-Shows',
        color='#8172B3',
        fmt='%.1f'
    )

    helpers.plot_single_metric(
        [entry.bookings for entry in car.GlobalRegistry.days],
        day_names,
        title="Bookings Per Day",
        ylabel = "Number of Bookings"
    )

    helpers.plot_run_distribution(
        day_names,
        [entry.run_wait_times for entry in car.GlobalRegistry.days],
        "Average Wait Time Per Run",
        "Average Wait Time"
    )

    helpers.plot_qq_by_day(
        day_names,
        [entry.run_wait_times for entry in car.GlobalRegistry.days]
    )

    helpers.plot_run_distribution(
        day_names,
        [entry.booking_ratio for entry in car.GlobalRegistry.days],
        "Average Booking Ratio",
        "Booking Ratio %"
    )
