"""Example client."""
import asyncio
import getpass
import json
import os
import time

import pygame
import websockets
import collections

pygame.init()
program_icon = pygame.image.load("data/icon2.png")
pygame.display.set_icon(program_icon)

# Global variables
sight_memory = {}       # Memory of the sight of the snake - [{(x, y) : food_type}, ...]
zigzag_moves_x = 12      # Number of moves left to move horizontally in the zigzag pattern after moving vertically across the map
zigzag_moves_y = 0      # Number of moves left to move vertically in the zigzag pattern after moving horizontally across the map
visit_cooldown = 0      # Cooldown to visit the same square again

    # State variables
body = []               # Positions of the body of the snake
map_size = []           # Size of the map
map_walls = []          # Walls of the map
sight_range = 0         # Range of sight of the snake
traverse = True         # If the map is traversable
sight = {}              # Squares that the snake can see

def print_map():
    # Print whole map with sight memory, with color coding
    print("\033[H\033[J")    # clear whole terminal
    global sight_memory
    for x in range(map_size[0]):
        print("-", end="")
    print()

    for y in range(map_size[1]):
        for x in range(map_size[0]):
            if (x, y) in sight_memory:
                if sight_memory[(x, y)] == 0: # Empty no color
                    print(" ", end="")
                elif sight_memory[(x, y)] == 1: # Wall white
                    print("\033[1;37;40m" + "█" + "\033[0m", end="")
                elif sight_memory[(x, y)] == 2: # Food red
                    print("\033[1;31;40m" + "█" + "\033[0m", end="")
                elif sight_memory[(x, y)] == 3: # Superfood blue
                    print("\033[1;34;40m" + "█" + "\033[0m", end="")
                elif sight_memory[(x, y)] == 4: # Snake body green
                    print("\033[1;32;40m" + "█" + "\033[0m", end="")
                elif sight_memory[(x, y)] > 5:  # Cooldown yellow
                    print("\033[1;33;40m" + "█" + "\033[0m", end="")
                else:
                    sight_memory[(int(x), int(y))] = 0
                    print(" ", end="")
            else:
                print(" ", end="")

        print()
    
# Function to update the sight memory
def update_sight_memory():
    # sight = { 'x' : { 'y' : value }, ... }
    # value = 0 (empty), 2 (food), 3 (superfood)
    # sight_memory = [{(x, y) : food_type}, ...]

    global sight_memory
    global visit_cooldown

    # area of the map divided by the area of the sight range
    visit_cooldown = int ((map_size[0] * map_size[1]) / (sight_range * sight_range)) + 5

    # Update the sight memory
    for x, y_dict in sight.items():
        for y, value in y_dict.items():
            # Check if the square is empty
            if value == 0:
                sight_memory[(int(x), int(y))] = visit_cooldown
            if value == 1:
                sight_memory[(int(x), int(y))] = 1
            # Check if the square has food
            elif value == 2 or value == 3:
                sight_memory[(int(x), int(y))] = value
            # Check if the square has a snake body
            elif value == 4:
                sight_memory[(int(x), int(y))] = 4
            # Reset the cooldown of the square
            elif value == 5:
                sight_memory[(int(x), int(y))] = 0
    
    # Decrease the cooldown of the squares
    for key in list(sight_memory.keys()):
        if sight_memory[key] > 5:
            sight_memory[key] -= 1
        if sight_memory[key] == 5:
            sight_memory[key] = 0

    # Print the map
    print_map()
    
# Finds the path to the closest food, avoiding obstacles, and returns the next move
from collections import deque

def dfs():
    """Breadth-First Search to find the shortest path to food in sight_memory."""
    global body, sight_memory

    # Start position (the head of the snake)
    start = body[0]
    
    # BFS queue, each entry is a tuple: (current_position, path_taken)
    queue = deque([(start, [])])
    
    # Visited set to avoid re-processing cells
    visited = set()
    visited.add(tuple(start))
    print("Visited: ", visited)

    # Directions (left, right, up, down) for neighbor cells
    directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]

    while queue:
        (x, y), path = queue.popleft()

        # Check if we found food or superfood
        if sight_memory.get((x, y)) in {2, 3}:  # Found food or superfood
            return path + [(x, y)]

        # Process neighbors
        for dx, dy in directions:
            next_pos = (x + dx, y + dy)

            # Check if position is in sight memory and is passable
            if next_pos in sight_memory and next_pos not in visited:
                cell_value = sight_memory[next_pos]

                # Continue only if the cell is empty, food, or superfood, and cooldown is not high
                if cell_value in {0, 2, 3} or (cell_value > 5 and cell_value < 15):
                    visited.add(next_pos)
                    queue.append((next_pos, path + [next_pos]))

    # Return None if no path to food is found
    return None



# Returns the path to the closest food, if it exists
def next_move():
    path = dfs()
    if path:
        # Calculate the direction to take for the next step
        next_position = path[0]
        head_x, head_y = body[0]
        next_x, next_y = next_position

        # Determine move based on the difference in coordinates
        if next_x < head_x:
            return "a"  # left
        elif next_x > head_x:
            return "d"  # right
        elif next_y < head_y:
            return "w"  # up
        elif next_y > head_y:
            return "s"  # down
    else:
        return "w"  # Default move if no path is found

    
        


            
async def agent_loop(server_address="localhost:8000", agent_name="student"):
    async with websockets.connect(f"ws://{server_address}/player") as websocket:
        # Receive information about static game properties
        await websocket.send(json.dumps({"cmd": "join", "name": agent_name}))

        # Next 3 lines are not needed for AI agent
        SCREEN = pygame.display.set_mode((299, 123))
        SPRITES = pygame.image.load("data/pad.png").convert_alpha()
        SCREEN.blit(SPRITES, (0, 0))
        
        # Initialize the flags
        get_map_size = False        # flag to get the map size
        get_map_walls = False       # flag to get the map walls
        set_zigzag_moves = True     # flag to set the zigzag moves
        
        # Initialize global variables
        global sight_memory
        global zigzag_moves_x
        global zigzag_moves_y
        global visit_cooldown
        global body
        global map_size
        global map_walls
        global sight_range
        global traverse
        global sight
        
        # Wait for the state to be receive
        state = None
        while not state:
            state = json.loads(await websocket.recv())
        # Get the initial state of the game

        print(state)

        # Get the size of the map
        map_size_state = state.get('size')
    
        # Get the size of the map
        if (not get_map_size) and map_size_state:
            map_size = map_size_state
            get_map_size = True
        
        # Get the walls of the map
        map_walls = [] 
        map_state = state.get('map')                
        if map_state and not get_map_walls:
            for row in map_state:
                map_walls.append(row)
            
            # Insert the walls of the map in the sight memory
            for y in range(map_size[1]):
                for x in range(map_size[0]):
                    if map_walls[x][y] == 1:
                        sight_memory[(x, y)] = 1
                        
        # Main loop
        while True:
            try:                
                #  state[size] = [ x, y ] (width - height, of the map)
                #  state[map] = [x][y] = 1 (wall), 0 (empty) (map of the game, x corresponds to width/columns and y to height/rows) [y1, y2, y3, ... , yn] [y1, y2, y3, ... , yn] ... [y1, y2, y3, ... , yn]
                #  state[body] = [ [ x,y ] , ... , [ x,y ] ] (positions of the body)
                #  state[range] = int (range of sight)
                #  state[traverse] = bool (if the map is traversable)
                #  state[sight] = { 'x' : { 'y' : value }, ... } (squares that snake can see)
                #  value = 0 (empty), 1 (wall), 2 (food), 3 (superfood), 4 (snake body)
                #  superfood can change traversability of the map, increase the size of the snake and change range of sight

                # Start timer
                start = time.time()

                # Get the state of the game
                state = json.loads(await websocket.recv())
                key = ""

                # Get the body of the snake
                while body == []:
                    body = state.get('body')

                # Get the range of sight
                while not sight_range:
                    sight_range = state.get('range')
                
                # Get if the map is traversable
                traverse = state.get('traverse')

                # Get the sight of the snake
                sight = state.get('sight')

                # Set the zigzag moves
                if set_zigzag_moves:
                    zigzag_moves_y = sight_range
                    zigzag_moves_x = body[0][0] - sight_range
                    set_zigzag_moves = False

                # Update the sight memory
                if sight:
                    update_sight_memory()
                    pass

                key = next_move()



                # Send the key to the server
                await websocket.send(json.dumps({"cmd": "key", "key": key}))
                for x in range(map_size[0]):
                    print("-", end="")
                
                # Score and traversability of the map
                print(f"\nScore: {state.get('score')} Tr: {traverse} Cd: {visit_cooldown} Steps: {state.get('step')}")

                # End timer
                end = time.time()
                print(f"Time: {end - start}")
                    
                
                

                
            except websockets.exceptions.ConnectionClosedOK:
                print("Server has cleanly disconnected us")
                return

            # Next line is not needed for AI agent
            pygame.display.flip()


# DO NOT CHANGE THE LINES BELLOW
# You can change the default values using the command line, example:
# $ NAME='arrumador' python3 client.py
loop = asyncio.get_event_loop()
SERVER = os.environ.get("SERVER", "localhost")
PORT = os.environ.get("PORT", "8000")
NAME = os.environ.get("NAME", "Cerqueira")
loop.run_until_complete(agent_loop(f"{SERVER}:{PORT}", NAME))
