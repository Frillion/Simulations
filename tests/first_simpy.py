import simpy

def event_happening(env: simpy.Environment):
    while True:
        print(f"This is timestep {env.now}")
        yield env.timeout(2)
    

env = simpy.Environment()
p = env.process(event_happening(env))
env.run()
