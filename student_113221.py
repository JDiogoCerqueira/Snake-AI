"""Example client."""
import asyncio
import getpass
import json
import os
import websockets
import random

async def agent_loop(server_address="localhost:8000", agent_name="student"):
    """Example client loop."""
    async with websockets.connect(f"ws://{server_address}/player") as websocket:
        # Receive information about static game properties
        await websocket.send(json.dumps({"cmd": "join", "name": agent_name}))

        # let's assume the body always starts facing the right
        direction = "w"
        opposite_direction = {
            "w" : "s",
            "a" : "d",
            "s" : "w",
            "d" : "a"
        }
        keys = ["w", "a", "s", "d"]

        while True:
            try:
                state = json.loads(
                    await websocket.recv()
                )  # receive game update, this must be called timely or your game will get out of sync with the server

                # for debugging only
                # print(state)

                key = ""

                # Decide on the best key
                while "body" in state:
                    while key == "" or key == opposite_direction[direction]:
                        # a highly sophisticated search algorithm, pushing the limits of conventional understanding
                        key = random.choice(keys)

                    direction = key

                    print(f"KEY: {key}")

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
