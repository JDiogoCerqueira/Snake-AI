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

def print_map_console(map_size, body, map_walls, sight):
    width, height = map_size
    map_representation = [["." for _ in range(width)] for _ in range(height)]
    
    # Add walls to the map
    for (wall_x, wall_y) in map_walls:
        map_representation[wall_y][wall_x] = "#"
    
    # Add the body of the snake to the map
    for i, (body_x, body_y) in enumerate(body):
        if i == 0:
            map_representation[body_y][body_x] = "H"  # Head of the snake
        else:
            map_representation[body_y][body_x] = "O"  # Body of the snake
    
    # Add fruits from sight to the map
    for x_str, y_dict in sight.items():
        x = int(x_str)
        for y_str, value in y_dict.items():
            y = int(y_str)
            if value == 2:  # Only add fruits (value == 2)
                map_representation[y][x] = "F"
            elif value == 3: # Only add superfruits (value == 3)
                map_representation[y][x] = "S"

    # Print each row of the map
    for row in map_representation:
        print(" ".join(row))
    print("\n" + "-" * (2 * width))  # Divider for readability

def wrap_around(x, y, width, height):
    return x % width, y % height

def opposite(direction):
    opposites = {"w": "s", "s": "w", "a": "d", "d": "a"}
    return opposites[direction]

def body_parts_are_separated(head, body, map_size):
    width, height = map_size

    wrapped_head_x, wrapped_head_y = wrap_around(head[0], head[1], width, height)

    head_left = wrapped_head_x < width // 2
    body_left = body[1][0] < width // 2  

    head_top = wrapped_head_y < height // 2
    body_top = body[1][1] < height // 2  

    return (head_left != body_left) or (head_top != body_top)


def isgoingleft(head, body, map_size):
    wrapped_head_x = wrap_around(head[0] + 1, head[1], *map_size)[0]
    return wrapped_head_x == body[1][0]

def isgoingright(head, body, map_size):
    wrapped_head_x = wrap_around(head[0] - 1, head[1], *map_size)[0]
    return wrapped_head_x == body[1][0]

def isgoingdown(head, body, map_size):
    wrapped_head_y = wrap_around(head[0], head[1] - 1, *map_size)[1]
    return wrapped_head_y == body[1][1]

def isgoingup(head, body, map_size):
    wrapped_head_y = wrap_around(head[0], head[1] + 1, *map_size)[1]
    return wrapped_head_y == body[1][1]

def traverse_chase(map_size, body, foodx, foody, enemy_body):
    head = tuple(body[0])  
    target_position = (foodx, foody)
    width, height = map_size
    enemy_body_set = set(enemy_body)

    # Convert body to a set for faster collision checks
    body_set = set(tuple(segment) for segment in body)

    # Queue with (position, path_taken)
    queue = collections.deque([(head, [])])  
    visited = set([head])  

    while queue:
        (x, y), path = queue.popleft()

        # If we've reached the food, return the first move in the path
        if (x, y) == target_position:
            if path:
                return path[0]  # The initial move towards the target

        # Explore in all four directions with priority
        for direction, (dx, dy) in zip(["w", "s", "a", "d"], [(0, -1), (0, 1), (-1, 0), (1, 0)]):
            nx, ny = wrap_around(x + dx, y + dy, width, height)
            next_position = (nx, ny)

            # Check if the next position is safe (not visited, not body)
            if next_position not in visited and next_position not in body_set and next_position not in enemy_body_set:
                visited.add(next_position)
                queue.append((next_position, path + [direction]))  # Append direction to path

    # Return an empty string if no path is found
    return ""

def traverse_search(map_size, body, sight_range, counter_down_steps, search_target_position, current_direction, previous_vertical_direction, previous_horizontal_direction, enemy_body):
    head_x, head_y = body[0]
    width, height = map_size
    body_set = set(tuple(segment) for segment in body)
    enemy_body_set = set(enemy_body)

    # Movement directions with deltas
    directions = {
        "w": (0, -1),  # Up
        "s": (0, 1),   # Down
        "a": (-1, 0),  # Left
        "d": (1, 0)    # Right
    }
    
    if 20>len(body)>10:
        depth_body_size = (int)(len(body)*0.7)
    elif len(body)>20:
        depth_body_size = (int)(len(body)*0.5)
    else:
        depth_body_size = 4
        
    # Determine search pattern direction priority
    if head_x != search_target_position[0] and current_direction == "d":
        # Moving right to reach the target column
        direction_priority = ["d", "s", "w", "a"]
    elif counter_down_steps < sight_range * 2:
        # Moving down for the specified number of steps
        direction_priority = ["s", "d", "a", "w"]
    else:
        # If target position is reached and down steps are completed, resume moving right
        direction_priority = ["d", "s", "w", "a"]

    # Queue for BFS with state (x, y, direction, path taken, depth)
    queue = collections.deque([(head_x, head_y, current_direction, [], 0)])
    visited = set([(head_x, head_y)])

    while queue:
        x, y, direction, path, depth = queue.popleft()

        # Return if we’ve reached a valid path to follow the search pattern
        if depth >= depth_body_size and path:
            return path[0]

        # Explore each direction in priority order
        for next_direction in direction_priority:
            dx, dy = directions[next_direction]
            nx, ny = (x + dx) % width, (y + dy) % height
            new_position = (nx, ny)

            # Avoid collisions and loops, and ensure no immediate reversal
            if new_position not in body_set and next_direction != opposite(direction) and new_position not in enemy_body_set:
                if new_position not in visited:
                    visited.add(new_position)
                    queue.append((nx, ny, next_direction, path + [next_direction], depth + 1))

                    # Return the first valid move to maintain the search pattern
                    if depth == 0:  
                        return next_direction

    return ""


def no_traverse_chase(map_size, body, foodx, foody, map_walls, enemy_body):
    head = tuple(body[0])
    target_position = (foodx, foody)
    width, height = map_size

    # Queue for BFS with initial state
    queue = collections.deque([(head, [])])
    visited = set([head])
    enemy_body_set = set(enemy_body)
    
    # Body set for quick lookup and to keep track of future snake positions
    body_set = set(tuple(segment) for segment in body)
    while queue:
        (x, y), path = queue.popleft()

        # If the target position is reached, return the first step in the path
        if (x, y) == target_position:
            return path[0] if path else ""

        # Explore each possible direction
        for direction, (dx, dy) in zip(["w", "s", "a", "d"], [(0, -1), (0, 1), (-1, 0), (1, 0)]):
            nx, ny = x + dx, y + dy

            # Check map boundaries
            if 0 <= nx < width and 0 <= ny < height:
                new_position = (nx, ny)

                # Avoid revisiting positions or colliding with body or walls
                if new_position not in visited and new_position not in body_set and new_position not in map_walls and new_position not in enemy_body_set:
                    # Add the position to visited and queue it for further exploration
                    visited.add(new_position)
                    queue.append((new_position, path + [direction]))

                    # Update body set for the next round to predict future collisions
                    body_set.add(new_position)

    return ""


def no_traverse_search(map_size, body, map_walls, current_direction, previous_vertical_direction, previous_horizontal_direction, enemy_body):
    head_x, head_y = body[0]
    width, height = map_size

    # Define movement directions with deltas
    directions = {
        "w": (0, -1),  # Up
        "s": (0, 1),   # Down
        "a": (-1, 0),  # Left
        "d": (1, 0)    # Right
    }
    
    if 20>len(body)>10:
        depth_body_size = (int)(len(body)*0.7)
    elif len(body)>20:
        depth_body_size = (int)(len(body)*0.5)
    else:
        depth_body_size = 4

    # Set adaptive priorities based on the current and previous directions
    if current_direction == "s" and previous_horizontal_direction == "d":
        direction_priority = ["s", "d", "a", "w"]
    elif current_direction == "s" and previous_horizontal_direction == "a":
        direction_priority = ["s", "a", "d", "w"]
    elif current_direction == "w" and previous_horizontal_direction == "d":
        direction_priority = ["w", "d", "a", "s"]
    elif current_direction == "w" and previous_horizontal_direction == "a":
        direction_priority = ["w", "a", "d", "s"]
    elif current_direction == "d" and previous_vertical_direction == "s":
        direction_priority = ["d", "s", "w", "a"]
    elif current_direction == "d" and previous_vertical_direction == "w":
        direction_priority = ["d", "w", "s", "a"]
    elif current_direction == "a" and previous_vertical_direction == "s":
        direction_priority = ["a", "s", "w", "d"]
    elif current_direction == "a" and previous_vertical_direction == "w":
        direction_priority = ["a", "w", "s", "d"]

    # Convert body parts and walls to sets for efficient collision checking
    body_set = set(tuple(segment) for segment in body)
    wall_set = set(map_walls)
    enemy_body_set = set(enemy_body)

    # BFS queue with state (x, y, direction, path taken, depth)
    queue = collections.deque([(head_x, head_y, current_direction, [], 0)])
    visited = set([(head_x, head_y)])

    while queue:
        x, y, direction, path, depth = queue.popleft()

        # Stop at depth equal to body size // 2 and check for a valid path of at least body size // 2 moves
        if depth >= depth_body_size and path:
            return path[0]  # Return the initial move if it allows safe navigation for body size // 2 moves

        # Explore each direction in priority order
        for next_direction in direction_priority:
            dx, dy = directions[next_direction]
            nx, ny = x + dx, y + dy

            # Skip invalid moves that go out of bounds
            if not (0 <= nx < width and 0 <= ny < height):
                continue

            # Avoid body or wall collisions and ensure no immediate reversal
            new_position = (nx, ny)
            if new_position not in body_set and new_position not in wall_set and next_direction != opposite(direction) and new_position not in enemy_body_set:
                if new_position not in visited:
                    visited.add(new_position)
                    queue.append((nx, ny, next_direction, path + [next_direction], depth + 1))

    return ""


async def agent_loop(server_address="localhost:8000", agent_name="student"):
    """Example client loop."""
    async with websockets.connect(f"ws://{server_address}/player") as websocket:
        # Receive information about static game properties
        await websocket.send(json.dumps({"cmd": "join", "name": agent_name}))

        # Next 3 lines are not needed for AI agent
        SCREEN = pygame.display.set_mode((299, 123))
        SPRITES = pygame.image.load("data/pad.png").convert_alpha()
        SCREEN.blit(SPRITES, (0, 0))
        
        map_size = []
        map_walls = []
        get_current_position = False
        counter_down_steps = 0
        counter_down_steps_no_traverse = 0
        counter_up_steps_no_traverse = 0
        current_position = ()
        search_target_position = (0,0)
        previous_horizontal_direction = None
        previous_vertical_direction = None
        current_direction = "d"
        previous_horizontal_direction = "d"
        previous_vertical_direction = "s"
        steps = 0
        enemy_body = []
        
        

        while True:
            try:
                state = json.loads(
                    await websocket.recv()
                )  # receive game update, this must be called timely or your game will get out of sync with the server
                #print(
                #    state
                #)  # print the state, you can use this to further process the game state
                # Next lines are only for the Human Agent, the key values are nonetheless the correct ones!
                
                key = ""
                
                
                start = time.time()
                
                
                
                #  state[size] = [ x, y ] (width - height, of the map)
                #  state[map] = [x][y] = 1 (wall), 0 (empty) (map of the game, x corresponds to width/columns and y to height/rows) [y1, y2, y3, ... , yn] [y1, y2, y3, ... , yn] ... [y1, y2, y3, ... , yn]
                #  state[body] = [ [ x,y ] , ... , [ x,y ] ] (positions of the body)
                #  state[range] = int (range of sight)
                #  state[traverse] = bool (if the map is traversable)
                #  state[sight] = { 'x' : { 'y' : value }, ... } (squares that snake can see)
                #  value = 0 (empty), 1 (wall), 2 (food), 3 (superfood), 4 (snake body)
                #  superfood can change traversability of the map, increase the size of the snake and change range of sight
                

                map_size_state = state.get('size')
                
                # get the size of the map, should only be done once
                if map_size_state:
                    map_size = map_size_state
                
                # get the walls of the map
                map_state = state.get('map')                
                if map_state:

                    for x in range(len(map_state)):  
                        for y in range(len(map_state[x])): 
                            if map_state[x][y] == 1: 
                                map_walls.append((x, y))  

                # get all info about snake body
                body = state.get('body')
                
                # get the range of sight
                sight_range = state.get('range')
                
                # get if the map is traversable
                traverse = state.get('traverse')
                
                # get the sight of the snake
                sight = state.get('sight')
                
                
                if sight:
                    for x in sight:
                        for y in sight[x]:
                            if sight[x][y] == 4:
                                if [int(x), int(y)] not in body:
                                    enemy_body.append((int(x), int(y)))
                
                # if the map is traversable
                if traverse:
                    
                    food_found = False
                    
                    # if food or superfood is in sight, chase algorithm
                    if sight:
                        for x in sight:
                            for y in sight[x]:
                                
                                # if food is in sight, chase algorithm
                                if sight[x][y] == 2: 
                                    
                                    if body[0] == [int(x), int(y)]:
                                        continue
                                    key = traverse_chase(map_size, body, int(x), int(y),enemy_body)
                                    food_found = True
                                    break
                                
                            if food_found:
                                break
                                    
                    # if no food or superfood is in sight, search algorithm
                    if not food_found:
                        
                        if body:
                            if isgoingdown(body[0], body, map_size):
                                counter_down_steps_no_traverse += 1
                                counter_up_steps_no_traverse = 0
                                current_direction = "s"
                                previous_vertical_direction = "s"
                                counter_down_steps += 1
                                get_current_position = False
                                
                            if isgoingright(body[0], body, map_size):
                                counter_down_steps_no_traverse = 0
                                counter_up_steps_no_traverse = 0
                                current_direction = "d"
                                previous_horizontal_direction = "d"
                                counter_down_steps = 0
                                if not get_current_position:
                                    current_position = body[0]
                                    search_target_position = wrap_around(current_position[0] + map_size[0] - 1, current_position[1], map_size[0], map_size[1])
                                    get_current_position = True
                            
                            if isgoingleft(body[0], body, map_size):
                                counter_down_steps_no_traverse = 0
                                counter_up_steps_no_traverse = 0
                                current_direction = "a"
                                previous_horizontal_direction = "a"
                                
                            if isgoingup(body[0], body, map_size):
                                counter_down_steps_no_traverse = 0
                                counter_up_steps_no_traverse +=1
                                current_direction = "w"
                                previous_vertical_direction = "w"
               
                        key = traverse_search(map_size, body, sight_range, counter_down_steps, search_target_position, current_direction, previous_vertical_direction, previous_horizontal_direction,enemy_body)
                                    
                                   
                # if the map is not traversable
                else:
                    
                    food_found = False
                    
                    if sight:
                        for x in sight:
                            for y in sight[x]:
                                
                                # if food or superfood is in sight, chase algorithm
                                if sight[x][y] == 2 or sight[x][y] == 3:
                                    
                                    if body[0] == [int(x), int(y)]:
                                        continue
                                    
                                    if (body[0][0] - int(x) > map_size[0] // 2) or (body[0][1] - int(y) > map_size[1] // 2) or (body[0][0] - int(x) < -map_size[0] // 2) or (body[0][1] - int(y) < -map_size[1] // 2):
                                        continue
                                    else:
                                        key = no_traverse_chase(map_size, body, int(x), int(y), map_walls,enemy_body)
                                        
                                    food_found = True
                                    break
                                
                            if food_found:
                                break
                                    
                    # if no food or superfood is in sight, search algorithm
                    if not food_found:
                        if body:
                            if isgoingdown(body[0], body, map_size):
                                counter_down_steps_no_traverse += 1
                                counter_up_steps_no_traverse = 0
                                current_direction = "s"
                                previous_vertical_direction = "s"
                                
                            if isgoingright(body[0], body, map_size):
                                counter_down_steps_no_traverse = 0
                                counter_up_steps_no_traverse = 0
                                current_direction = "d"
                                previous_horizontal_direction = "d"
                            
                            if isgoingleft(body[0], body, map_size):
                                counter_down_steps_no_traverse = 0
                                counter_up_steps_no_traverse = 0
                                current_direction = "a"
                                previous_horizontal_direction = "a"
                                
                            if isgoingup(body[0], body, map_size):
                                counter_down_steps_no_traverse = 0
                                counter_up_steps_no_traverse +=1
                                current_direction = "w"
                                previous_vertical_direction = "w"
                            key = no_traverse_search(map_size, body, map_walls, current_direction, previous_vertical_direction, previous_horizontal_direction,enemy_body)

                await websocket.send(json.dumps({"cmd": "key", "key": key}))
                
                
                
                end = time.time()
                
                print("time = " ,end - start,"\n\n\n") 
                
                print("score = ",state.get('score'))
                
                print("traverse = ",traverse)
                print("current_direction = ",current_direction)
                
                if body is not None and map_walls is not None:
                    print_map_console(map_size, body, map_walls, sight)
                else:
                    print("Body or map walls are not defined yet.")
                    
                steps += 1

                print("steps = ",steps)
                
                #human start
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        pygame.quit()

                    if event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_UP:
                            key = "w"
                        elif event.key == pygame.K_LEFT:
                            key = "a"
                        elif event.key == pygame.K_DOWN:
                            key = "s"
                        elif event.key == pygame.K_RIGHT:
                            key = "d"
                        elif event.key == pygame.K_SPACE:
                            key = " "
                        elif event.key == pygame.K_a:
                            key = "A"
                        elif event.key == pygame.K_b:
                            key = "B"

                        elif event.key == pygame.K_d:
                            import pprint

                            pprint.pprint(state)

                        await websocket.send(
                            json.dumps({"cmd": "key", "key": key})
                        )  # send key command to server - you must implement this send in the AI agent
                        break
                #human end
                
                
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
NAME = os.environ.get("NAME", "student") 
loop.run_until_complete(agent_loop(f"{SERVER}:{PORT}", NAME))
