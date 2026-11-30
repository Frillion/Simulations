import simpy
import numpy as np

class Board:
    state = {}
    def __init__(self) -> None:
        for i in range(8):
            self.state[(1,i)] = 0
            self.state[(6,i)] = 
            if i == 0 or i == 7:
                self.state[(0,i)] = "R"
                self.state[(7,i)] = "R"
            if i == 1 or i == 6:
                self.state[(0,i)] = "N"
                self.state[(7,i)] = "N"
            if i == 2 or i == 5:
                self.state[(0,i)] = "B"
                self.state[(7,i)] = "B"
            if i == 3:
                self.state[(0,i)] = "K"
                self.state[(7,i)] = "K"
            if i == 4:
                self.state[(0,i)] = "Q"
                self.state[(7,i)] = "Q"

def get_rook_moves(current,env,white):
    pass

def get_legal_moves(piece, env):
    pass

