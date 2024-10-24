"""Example client."""
import asyncio
import getpass
import json
import os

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

        # Next 3 lines are not needed for AI agent
        SCREEN = pygame.display.set_mode((299, 123))
        SPRITES = pygame.image.load("data/pad.png").convert_alpha()
        SCREEN.blit(SPRITES, (0, 0))

        direction_index = 0
        steps_in_current_direction = 0
        max_steps_in_current_direction = 1
        change_direction_counter = 0

        directions = ["w", "d", "s", "a"]  # Up, Right, Down, Left
        opposite_directions = {"w": "s", "s": "w", "a": "d", "d": "a"}

        while True:
            try:
                state = json.loads(await websocket.recv())  # receive game update
                sight = state.get('sight')
                body = state.get('body')
                traverse = state.get('traverse')

                key = ""

                if sight:
                    fruit_position = None
                    agent_position = None
                    body_positions = set()

                    for x in sight.keys():
                        ydir = sight[x]
                        for y in ydir.keys():
                            z = ydir[y]
                            if z == 2:
                                fruit_position = (int(x), int(y))
                            if z == 4:
                                agent_position = (int(x), int(y))
                            if z == 1 or z == 4:
                                body_positions.add((int(x), int(y)))

                    if fruit_position and agent_position:
                        dx = fruit_position[0] - agent_position[0]
                        dy = fruit_position[1] - agent_position[1]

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

                        # Avoid moving into the body
                        next_position = {
                            "w": (agent_position[0], agent_position[1] - 1),
                            "s": (agent_position[0], agent_position[1] + 1),
                            "a": (agent_position[0] - 1, agent_position[1]),
                            "d": (agent_position[0] + 1, agent_position[1]),
                        }[key]

                        if next_position in body_positions:
                            key = ""
                    else:
                        # No fruit in sight, move in a spiral pattern
                        while True:
                            key = directions[direction_index]
                            next_position = {
                                "w": (agent_position[0], agent_position[1] - 1),
                                "s": (agent_position[0], agent_position[1] + 1),
                                "a": (agent_position[0] - 1, agent_position[1]),
                                "d": (agent_position[0] + 1, agent_position[1]),
                            }[key]

                            if next_position not in body_positions:
                                break

                            direction_index = (direction_index + 1) % len(directions)

                        steps_in_current_direction += 1

                        if steps_in_current_direction >= max_steps_in_current_direction:
                            steps_in_current_direction = 0
                            direction_index = (direction_index + 1) % len(directions)
                            change_direction_counter += 1

                            if change_direction_counter % 2 == 0:
                                max_steps_in_current_direction += 1

                # Avoid moving in the opposite direction of the current movement
                if key and opposite_directions[key] == directions[(direction_index - 1) % len(directions)]:
                    direction_index = (direction_index + 1) % len(directions)
                    key = directions[direction_index]

                await websocket.send(json.dumps({"cmd": "key", "key": key}))  # send key command to server

            except websockets.exceptions.ConnectionClosedOK:
                print("Server has cleanly disconnected us")
                return

            # Next line is not needed for AI agent
            pygame.display.flip()


# DO NOT CHANGE THE LINES BELOW
# You can change the default values using the command line, example:
# $ NAME='arrumador' python3 client.py
loop = asyncio.get_event_loop()
SERVER = os.environ.get("SERVER", "localhost")
PORT = os.environ.get("PORT", "8000")
NAME = os.environ.get("NAME", "sr. algoritmo")
loop.run_until_complete(agent_loop(f"{SERVER}:{PORT}", NAME))
