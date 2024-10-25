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
        print(f'\n\033[1mSize: {state["size"]}, FPS: {state["fps"]}, Timeout: {state["timeout"]}\033[0m\n')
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

        while True:
            try:
                state = json.loads(
                    await websocket.recv()
                )  # receive game update, this must be called timely or your game will get out of sync with the server
                print_state(
                    state
                )  # print the state, you can use this to further process the game state
                # Next lines are only for the Human Agent, the key values are nonetheless the correct ones!
                key = ""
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
