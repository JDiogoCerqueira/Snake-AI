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

   
map_size = []


def traverse_chase(body, sight):
    return ""


def traverse_search(map_size, body, range, sight):
    return ""


def no_traverse_chase(map_size, body, sight):
    return ""


def no_traverse_search(map_size, body, range, sight):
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
                #  state[body] = [ [ x,y ] , ... , [ x,y ] ] (positions of the body)
                #  state[range] = int (range of sight)
                #  state[traverse] = bool (if the map is traversable)
                #  state[sight] = { 'x' : { 'y' : value }, ... } (squares that snake can see)
                #  value = 0 (empty), 1 (wall), 2 (food), 3 (superfood), 4 (snake body)
                #  superfood can change traversability of the map, increase the size of the snake and change range of sight
                
                get_map_size = state.get('size')
                
                if get_map_size:
                    map_size = get_map_size

                body = state.get('body')
                
                range = state.get('range')
                
                traverse = state.get('traverse')
                
                sight = state.get('sight')
                
                
                # if the map is traversable
                
                if traverse:
                    
                    if sight:
                        for x in sight:
                            for y in sight[x]:
                                
                                # if food or superfood is in sight, chase algorithm
                                if sight[x][y] == 2 or sight[x][y] == 3:
                                    
                                    key = traverse_chase(body, sight)
                                    
                                # if no food or superfood is in sight, search algorithm
                                else:
                                    
                                    key = traverse_search(map_size, body, range, sight)
                                    
                             
                                   
                # if the map is not traversable
                
                else:
                    
                    if sight:
                        for x in sight:
                            for y in sight[x]:
                                
                                # if food or superfood is in sight, chase algorithm
                                if sight[x][y] == 2 or sight[x][y] == 3:
                                    
                                    key = no_traverse_chase(map_size, body, sight)
                                    
                                # if no food or superfood is in sight, search algorithm
                                else:
                                    
                                    key = no_traverse_search(map_size, body, range, sight)
                   
                await websocket.send(json.dumps({"cmd": "key", "key": key}))
                
                
                
                    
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
