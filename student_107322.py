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


def wrap_around(x, y, width, height):
    return x % width, y % height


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

def traverse_chase(map_size, body, foodx, foody):
    head = tuple(body[0])  
    target_position = (foodx, foody)
    width, height = map_size

    queue = collections.deque([(head, [])])  
    visited = set([head])  

    while queue:
        (x, y), path = queue.popleft()

        if (x, y) == target_position:
            if path:  
                return path[0]

        for direction, (dx, dy) in zip(["w", "s", "a", "d"], [(0, -1), (0, 1), (-1, 0), (1, 0)]):
            nx, ny = wrap_around(x + dx, y + dy, width, height)
            if (nx, ny) not in visited and (nx, ny) not in body:
                visited.add((nx, ny))
                queue.append(((nx, ny), path + [direction]))

    return ""



def traverse_search(map_size, body, sight_range, counter_down_steps, current_position, search_target_position):
    head_x, head_y = body[0]
    width, height = map_size
    
    if isgoingleft(body[0], body, map_size):
        next_y = (head_y + 1) % height
        if (head_x, next_y) not in body:
            return "s"
         
    if isgoingup(body[0], body, map_size):
        next_x = (head_x + 1) % width
        if (next_x, head_y) not in body:
            return "d"

    if head_x != search_target_position[0]:
        next_x = (head_x + 1) % width
        if (next_x, head_y) not in body:  
            return "d"

    if counter_down_steps < sight_range * 2:
        next_y = (head_y + 1) % height
        if (head_x, next_y) not in body:  
            return "s"

    next_x = (head_x + 1) % width
    if (next_x, head_y) not in body:
        return "d"

    return ""

# this has a problem, when the fruit is in the other side of the map and traverse is off the snake cant cross the edges
# so it has to go the long way through the map but,
# if the snake is going straight against the wall and the fuit is in the exact row (or column) but on the other side,
# the command sent is to go straight back, obviously making the snake hit its own body.
# if for example the head is in [2,3] and the body  [1,3] and it is going right, it cant send "a"
def no_traverse_chase(map_size, body, foodx, foody, map_walls):
    head = tuple(body[0])
    target_position = (foodx, foody)
    width, height = map_size

    queue = collections.deque([(head, [])])
    visited = set([head])

    while queue:
        (x, y), path = queue.popleft()


        if (x, y) == target_position:
            if path:
                return path[0] if path else ""


        for direction, (dx, dy) in zip(["w", "s", "a", "d"], [(0, -1), (0, 1), (-1, 0), (1, 0)]):
            nx, ny = x + dx, y + dy


            if 0 <= nx < width and 0 <= ny < height:

                if (nx, ny) not in visited and (nx, ny) not in body and (nx, ny) not in map_walls:
                    visited.add((nx, ny))
                    queue.append(((nx, ny), path + [direction]))

    return ""




def no_traverse_search(map_size, body, sight_range, sight, map_walls, counter_down_steps_no_traverse, current_direction, counter_up_steps_no_traverse, previous_horizontal_direction = None, previous_vertical_direction = None):
    width, height = map_size
    head_x, head_y = body[0]

    if current_direction == "s":
        if head_y + 1 < height and (head_x, head_y + 1) not in body and (head_x, head_y + 1) not in map_walls:
            return "s"
        else:
            if head_y >= height - 1 and (head_x-1, head_y) not in map_walls and (head_x-1, head_y) not in body:
                if previous_horizontal_direction == "d":
                    return "a"
                else:
                    return "d"
            elif head_y >= height - 1 and (head_x+1, head_y) not in map_walls and (head_x+1, head_y) not in body:
                if previous_horizontal_direction == "a":
                    return "d"
                else:
                    return "a"
            elif (head_x-1 , head_y) not in map_walls and previous_horizontal_direction == "d" and (head_x-1, head_y) not in body:
                    return "a"
            elif (head_x+1 , head_y) not in map_walls and previous_horizontal_direction == "a" and (head_x+1, head_y) not in body:
                    return "d"

    elif current_direction == "w":
        if head_y - 1 >= 0 and (head_x, head_y - 1) not in body and (head_x, head_y - 1) not in map_walls:
            return "w" 
        else:
            if head_y == 0 and (head_x-1, head_y) not in map_walls and (head_x-1, head_y) not in body:
                if previous_horizontal_direction == "d": 
                    return "a" 
                else:
                    return "d"
                
            elif head_y == 0 and (head_x+1, head_y) not in map_walls and (head_x+1, head_y) not in body:
                if previous_horizontal_direction == "a":
                    return "d"
                else:
                    return "a"
                
            elif (head_x-1 , head_y) not in map_walls and previous_horizontal_direction == "d" and (head_x-1, head_y) not in body:
                return "a"
            elif (head_x+1 , head_y) not in map_walls and previous_horizontal_direction == "a" and (head_x+1, head_y) not in body:
                return "d"

    elif current_direction == "d":
        if head_x + 1 < width and (head_x + 1, head_y) not in body and (head_x + 1, head_y) not in map_walls:
            return "d" 
        else:
            if head_x >= width - 1 and (head_x, head_y-1) not in map_walls and (head_x, head_y-1) not in body:
                if previous_vertical_direction == "s":
                    return "w"
                else:
                    return "s"
            elif head_x >= width - 1 and (head_x, head_y+1) not in map_walls and (head_x, head_y+1) not in body:
                if previous_vertical_direction == "w":
                    return "s"
                else:
                    return "w" 
            elif (head_x, head_y-1) not in map_walls and previous_vertical_direction == "s" and (head_x, head_y-1) not in body:
                return "w"
            elif (head_x, head_y+1) not in map_walls and previous_vertical_direction == "w" and (head_x, head_y+1) not in body:
                return "s"
            
          
    elif current_direction == "a":
        if head_x - 1 >= 0 and (head_x - 1, head_y) not in body and (head_x - 1, head_y) not in map_walls:
            return "a"  
        else:
            if head_x == 0 and (head_x, head_y-1) not in map_walls and (head_x, head_y-1) not in body:
                if previous_vertical_direction == "s":
                    return "w"
                else:
                    return "s"
            elif head_x == 0 and (head_x, head_y+1) not in map_walls and (head_x, head_y+1) not in body:
                if previous_vertical_direction == "w":
                    return "s"
                else:
                    return "w"
            elif (head_x, head_y-1) not in map_walls and previous_vertical_direction == "s" and (head_x, head_y-1) not in body:
                return "w"
            elif (head_x, head_y+1) not in map_walls and previous_vertical_direction == "w" and (head_x, head_y+1) not in body:
                return "s"
            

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
        search_target_position = ()
        previous_horizontal_direction = None
        previous_vertical_direction = None
        
        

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
                print(map_walls) 
                # if the map is traversable
                if traverse:
                    
                    food_found = False
                    
                    # if food or superfood is in sight, chase algorithm
                    if sight:
                        for x in sight:
                            for y in sight[x]:
                                
                                # if food or superfood is in sight, chase algorithm
                                if sight[x][y] == 2 or sight[x][y] == 3:
                                    
                                    key = traverse_chase(map_size, body, int(x), int(y))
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
               
                        key = traverse_search(map_size, body, sight_range, counter_down_steps, current_position, search_target_position)
                                    
                                    
                             
                                   
                # if the map is not traversable
                else:
                    
                    food_found = False
                    
                    if sight:
                        for x in sight:
                            for y in sight[x]:
                                
                                # if food or superfood is in sight, chase algorithm
                                if sight[x][y] == 2 or sight[x][y] == 3:


                                    key = no_traverse_chase(map_size, body, int(x), int(y), map_walls)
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
                            key = no_traverse_search(map_size, body, sight_range, sight, map_walls, counter_down_steps_no_traverse, current_direction, counter_up_steps_no_traverse, previous_horizontal_direction, previous_vertical_direction)

                
                await websocket.send(json.dumps({"cmd": "key", "key": key}))
                
                
                
                end = time.time()
                print(end - start,"\n\n\n\n") 
                
                
                
                print(state.get('score'))
                
                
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
NAME = os.environ.get("NAME", getpass.getuser())
loop.run_until_complete(agent_loop(f"{SERVER}:{PORT}", NAME))
