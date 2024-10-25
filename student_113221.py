"""Example client."""
import asyncio
import getpass
import json
import os
import websockets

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

        while True:
            try:
                state = json.loads(
                    await websocket.recv()
                )  # receive game update, this must be called timely or your game will get out of sync with the server
                print_state(state)

                key = ""

                while True:
                    # Decide on the best key

                    await websocket.send(
                        json.dumps({"cmd": "key", "key": key})
                    )  # send key command to server - you must implement this send in the AI agent
                    break

            except websockets.exceptions.ConnectionClosedOK:
                print("Server has cleanly disconnected us")
                return

# DO NOT CHANGE THE LINES BELLOW
# You can change the default values using the command line, example:
# $ NAME='arrumador' python3 client.py
loop = asyncio.get_event_loop()
SERVER = os.environ.get("SERVER", "localhost")
PORT = os.environ.get("PORT", "8000")
NAME = os.environ.get("NAME", getpass.getuser())
loop.run_until_complete(agent_loop(f"{SERVER}:{PORT}", NAME))
