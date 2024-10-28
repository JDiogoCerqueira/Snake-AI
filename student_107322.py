"""Example client."""
import asyncio
import getpass
import json
import os

import pygame
import websockets
import collections

pygame.init()
program_icon = pygame.image.load("data/icon2.png")
pygame.display.set_icon(program_icon)


def wrap_around(x, y, width, height):
    return x % width, y % height


async def traverse_chase(websocket, map_size, body, foodx, foody):
    head = tuple(body[0])  
    target_position = (foodx, foody)
    width, height = map_size

    queue = collections.deque([(head, [])])  
    visited = set([head])  

    while queue:
        (x, y), path = queue.popleft()

        if (x, y) == target_position:
            if path:  
                await websocket.send(json.dumps({"cmd": "key", "key": path[0]}))
            return

        for direction, (dx, dy) in zip(["w", "s", "a", "d"], [(0, -1), (0, 1), (-1, 0), (1, 0)]):
            nx, ny = wrap_around(x + dx, y + dy, width, height)
            if (nx, ny) not in visited and (nx, ny) not in body:
                visited.add((nx, ny))
                queue.append(((nx, ny), path + [direction]))

    return


async def traverse_search(websocket, map_size, body, sight_range, sight):

    await websocket.send(json.dumps({"cmd": "key", "key": "d"}))
    return



async def no_traverse_chase(websocket, map_size, body, foodx, foody, map_walls):
    head = tuple(body[0])  # Get the snake's head position
    target_position = (foodx, foody)
    width, height = map_size

    queue = collections.deque([(head, [])])  # Queue of positions to explore
    visited = set([head])  # Track visited positions to avoid revisiting

    while queue:
        (x, y), path = queue.popleft()

        # If target position (food) is reached, send the first move command in the path
        if (x, y) == target_position:
            if path:
                await websocket.send(json.dumps({"cmd": "key", "key": path[0]}))
            return

        # Explore each possible direction and apply boundary and obstacle checks
        for direction, (dx, dy) in zip(["w", "s", "a", "d"], [(0, -1), (0, 1), (-1, 0), (1, 0)]):
            nx, ny = x + dx, y + dy

            # Check if the new position is within the map boundaries
            if 0 <= nx < width and 0 <= ny < height:
                # Check if the new position is not a wall, body, or already visited
                if (nx, ny) not in visited and (nx, ny) not in body and (nx, ny) not in map_walls:
                    visited.add((nx, ny))
                    queue.append(((nx, ny), path + [direction]))  # Append path with the new direction

    return





async def no_traverse_search(websocket, map_size, body, sight_range, sight, map_walls):
    return 
   
async def agent_loop(server_address="localhost:8000", agent_name="student"):
    """Example client loop."""
    async with websockets.connect(f"ws://{server_address}/player") as websocket:
        # Receive information about static game properties
        await websocket.send(json.dumps({"cmd": "join", "name": agent_name}))

        # Next 3 lines are not needed for AI agent
        SCREEN = pygame.display.set_mode((299, 123))
        SPRITES = pygame.image.load("data/pad.png").convert_alpha()
        SCREEN.blit(SPRITES, (0, 0))
        
        get_map_size = False
        get_map_walls = False
        map_size = []
        map_walls = []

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
                
                #  state[size] = [ x, y ] (width - height, of the map)
                #  state[map] = [x][y] = 1 (wall), 0 (empty) (map of the game, x corresponds to width/columns and y to height/rows) [y1, y2, y3, ... , yn] [y1, y2, y3, ... , yn] ... [y1, y2, y3, ... , yn]
                #  state[body] = [ [ x,y ] , ... , [ x,y ] ] (positions of the body)
                #  state[range] = int (range of sight)
                #  state[traverse] = bool (if the map is traversable)
                #  state[sight] = { 'x' : { 'y' : value }, ... } (squares that snake can see)
                #  value = 0 (empty), 1 (wall), 2 (food), 3 (superfood), 4 (snake body)
                #  superfood can change traversability of the map, increase the size of the snake and change range of sight
                
                map_size_state = state.get('size')
                
                if (not get_map_size) and map_size_state:
                    map_size = map_size_state
                    get_map_size = True
                    
                map_state = state.get('map')
                
                if map_state and not get_map_walls:

                    for x in range(len(map_state)):  
                        for y in range(len(map_state[x])): 
                            if map_state[x][y] == 1: 
                                map_walls.append((x, y))  

                    get_map_walls = True
                

                body = state.get('body')
                
                sight_range = state.get('range')
                
                traverse = state.get('traverse')
                
                sight = state.get('sight')
                
                # if the map is traversable
                
                if traverse:
                    
                    food_found = False
                    
                    if sight:
                        for x in sight:
                            for y in sight[x]:
                                
                                # if food or superfood is in sight, chase algorithm
                                if sight[x][y] == 2 or sight[x][y] == 3:
                                    
                                    await traverse_chase(websocket, map_size, body, int(x), int(y))
                                    food_found = True
                                    break
                                
                            if food_found:
                                break
                                    
                    # if no food or superfood is in sight, search algorithm
                    if not food_found:
                        await traverse_search(websocket, map_size, body, sight_range, sight)
                                    
                                    
                             
                                   
                # if the map is not traversable
                
                else:
                    
                    food_found = False
                    
                    if sight:
                        for x in sight:
                            for y in sight[x]:
                                
                                # if food or superfood is in sight, chase algorithm
                                if sight[x][y] == 2 or sight[x][y] == 3:
                                    
                                    await no_traverse_chase(websocket, map_size, body, int(x), int(y), map_walls)
                                    food_found = True
                                    break
                                
                            if food_found:
                                break
                                    
                    # if no food or superfood is in sight, search algorithm
                    if not food_found:
                        
                        await no_traverse_search(websocket, map_size, body, sight_range, sight, map_walls)

                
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
