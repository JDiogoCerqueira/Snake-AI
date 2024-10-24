"""Example client."""
import asyncio
import getpass
import json
import os
import collections

# Next 4 lines are not needed for AI agents, please remove them from your code!
import pygame
import websockets

pygame.init()
program_icon = pygame.image.load("data/icon2.png")
pygame.display.set_icon(program_icon)

def print_state(state):
    colour_map = {
        1: "\033[1m{}\033[0m",   # Bold white
        2: "\033[91m{}\033[0m",  # Red
        3: "\033[92m{}\033[0m",  # Green
        0: "\033[90m{}\033[0m"   # Grey
    }

    if 'map' in state and state['map']:
        print("\n\033[3m0                                                                                            47\033[0m\n")
        row_num = 0
        mirrored_map = [row[::-1] for row in state['map']]
        rotated_map = list(zip(*mirrored_map))[::-1]

        for row in rotated_map:
            for cell in row:
                print(colour_map.get(cell, "{}").format(cell), end=' ')
            if (row_num in [0, 23]):
                print(f" \033[3m{row_num}\033[0m")  # Newline after each row
            else:
                print()
            row_num += 1
    else:
        print(f"\n{state}")


async def agent_loop(server_address="localhost:8000", agent_name="student"):
    """Example client loop."""
    async with websockets.connect(f"ws://{server_address}/player") as websocket:
        # Receive information about static game properties
        await websocket.send(json.dumps({"cmd": "join", "name": agent_name}))

        directions = ["w", "d", "s", "a"]  # Up, Right, Down, Left
        opposite_directions = {"w": "s", "s": "w", "a": "d", "d": "a"}
        direction_vectors = {"w": (0, -1), "s": (0, 1), "a": (-1, 0), "d": (1, 0)}
        current_direction = "d"  # Start moving to the right

        while True:
            try:
                state = json.loads(await websocket.recv())  # receive game update
                print_state(state)
                sight = state.get('sight')
                body = state.get('body')  # [ [ x,y ] , ... , [ x,y ] ]
                traverse = state.get('traverse')

                key = ""

                if sight:
                    fruit_position = None
                    super_fruit_position = None
                    agent_position = None
                    body_positions = set(tuple(pos) for pos in body)
                    wall_positions = set()

                    for x in sight.keys():
                        ydir = sight[x]
                        for y in ydir.keys():
                            z = ydir[y]
                            if z == 2:
                                fruit_position = (int(x), int(y))
                            elif z == 3:
                                super_fruit_position = (int(x), int(y))
                            elif z == 4:
                                agent_position = (int(x), int(y))
                            elif z == 1:
                                wall_positions.add((int(x), int(y)))

                    target_position = fruit_position or super_fruit_position

                    if target_position and agent_position:
                        dx = target_position[0] - agent_position[0]
                        dy = target_position[1] - agent_position[1]

                        if abs(dx) > abs(dy):
                            if dx > 0:
                                key = "d"
                            else:
                                key = "a"
                        else:
                            if dy > 0:
                                key = "s"
                            else:
                                key = "w"

                        # Avoid moving into the body, walls, or moving backwards
                        next_position = {
                            "w": (agent_position[0], agent_position[1] - 1),
                            "s": (agent_position[0], agent_position[1] + 1),
                            "a": (agent_position[0] - 1, agent_position[1]),
                            "d": (agent_position[0] + 1, agent_position[1]),
                        }[key]

                        if (next_position in body_positions or
                            (not traverse and (next_position in wall_positions or
                                               next_position[0] < 0 or next_position[1] < 0 or
                                               next_position[0] >= 47 or next_position[1] >= 23)) or
                            key == opposite_directions[current_direction]):
                            key = ""
                    else:
                        # No fruit in sight, use BFS to explore the map
                        queue = collections.deque([(agent_position, [])])
                        visited = set()
                        found_move = False

                        while queue and not found_move:
                            current_pos, path = queue.popleft()
                            for direction in directions:
                                next_pos = (current_pos[0] + direction_vectors[direction][0],
                                            current_pos[1] + direction_vectors[direction][1])

                                if (next_pos not in visited and
                                    next_pos not in body_positions and
                                    (traverse or (next_pos not in wall_positions and
                                                  next_pos[0] >= 0 and next_pos[1] >= 0 and
                                                  next_pos[0] < 47 and next_pos[1] < 23))):
                                    if not path:
                                        key = direction
                                        found_move = True
                                        break
                                    queue.append((next_pos, path + [direction]))
                                    visited.add(next_pos)

                # Update current direction
                if key:
                    current_direction = key

                await websocket.send(json.dumps({"cmd": "key", "key": key}))  # send key command to server

            except websockets.exceptions.ConnectionClosedOK:
                print("Server has cleanly disconnected us")
                return

# DO NOT CHANGE THE LINES BELOW
# You can change the default values using the command line, example:
# $ NAME='arrumador' python3 client.py
loop = asyncio.get_event_loop()
SERVER = os.environ.get("SERVER", "localhost")
PORT = os.environ.get("PORT", "8000")
NAME = os.environ.get("NAME", "sr. algoritmo")
loop.run_until_complete(agent_loop(f"{SERVER}:{PORT}", NAME))