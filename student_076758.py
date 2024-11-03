import asyncio
import json
import os
import time

import pygame
import websockets

pygame.init()
program_icon = pygame.image.load("data/icon2.png")
pygame.display.set_icon(program_icon)

# TODO LIST
# 1. Make sure path doesn't include walls or edge-wrapping when not traversing - probably done
# 2. Search new path when food is eaten - probably done
# 3. When exploring, don't discard previous path if it's still valid


# Map-related constants
TILES = {'EMPTY': 0, 'WALL': 1, 'FOOD': 2, 'SUPERFOOD': 3, 'SNAKE_BODY': 4}
DIRECTIONS = {'UP': 'w', 'DOWN': 's', 'LEFT': 'a', 'RIGHT': 'd', 'DEFAULT': ''}

class SearchTree:
    def __init__(self, root, ):
        self.root = root
        self.nodes = [root]     # List of nodes in the tree
        self.visited = set()    # Set of visited nodes

    @property
    def length(self):
        return len(self.nodes)

    def get_path(self, x, y):
        node = self.get_node(x, y)
        if node:
            return node.get_path()
        return None
    
    def __str__(self):
        return f"Tree with {len(self.nodes)} nodes"
    
    def __repr__(self):
        return self.__str__()
    
class Node:
    def __init__(self, x, y, parent=None, cost=0):
        self.x, self.y = x, y
        self.parent = parent
        self.cost = cost

    # Gets the valid neighbors of the current node
    def get_neighbors(self, map_size, traverse, walls, body_set, enemybody_set):
        neighbors = []
        for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            if traverse:    # Wrap around the edges
                x, y = (self.x + dx) % map_size[0], (self.y + dy) % map_size[1]
            else:           # Stay within the map boundaries
                x, y = self.x + dx, self.y + dy
                if x < 0 or x >= map_size[0] or y < 0 or y >= map_size[1]:
                    #print(f"Node at ({self.x}, {self.y}) has out-of-bounds neighbor at ({x}, {y})")
                    continue
            neighbor_pos = (x, y)

            # Skip walls if not traversing
            if not traverse and neighbor_pos in walls:
                #print(f"Node at ({self.x}, {self.y}) has wall neighbor at ({x}, {y})")
                continue

            # Avoid body collisions
            if neighbor_pos in body_set or neighbor_pos in enemybody_set:
                #print(f"Node at ({self.x}, {self.y}) has body neighbor at ({x}, {y})")
                continue

            neighbors.append(Node(x, y, self, self.cost + 1))

        #print(f"Node at ({self.x}, {self.y}) neighbors: {neighbors}")
        return neighbors

    def get_path(self):
        path, node = [], self
        while node:
            path.append((node.x, node.y))
            node = node.parent
        return path[::-1]
    
    def __str__(self):
        return f"Node at ({self.x}, {self.y})"
    
    def __repr__(self):
        return self.__str__()

class Snake:
    def __init__(self, name, position=(-1, -1)):
        self.name = name
        self.body = [position]
        self.direction = DIRECTIONS['RIGHT']
        self.score = 0
        self.alive = True
        self.sight_range = 3
        self.path = []
        self.traverse = True
        self.cooldown_map = {}

    @property
    def head(self):
        return self.body[0]
    
    @property
    def body_set(self):
        return set(map(tuple, self.body))
    
    @property
    def length(self):
        return len(self.body)

    # Find what the next move should be
    def move(self, walls, food, superfood, enemy):
        # If the snake's head is on a food tile, recalculate the path
        if tuple(self.head) in food or tuple(self.head) in superfood:
            print("Food eaten, recalculating path")
            self.path = self.find_path_to_food(walls, food, superfood, enemy)
            if self.path:
                self.update_direction()
                return

        # If there's new food, try finding a path to it
        if food or superfood:
            print("Finding path to food")
            self.path = self.find_path_to_food(walls, food, superfood, enemy)
            if self.path:
                self.update_direction()
                return

        # If there's no path to food, explore unvisited tiles
        print("Exploring unvisited tiles")
        self.path = self.explore_unvisited(walls, enemy)
        
        self.update_direction()

    # Update the cooldown values for each tile
    def decrement_cooldown(self):
        for tile, cooldown in list(self.cooldown_map.items()):
            if cooldown > 1:
                self.cooldown_map[tile] -= 1
            else:
                self.cooldown_map.pop(tile)  # Remove when cooldown reaches zero

    # Update the snake's body with the information from the server
    def update_body(self, body):
        self.body = body

    # Update direction based on the next movement in path with edge wrapping
    def update_direction(self):
        if self.path is None or len(self.path) <= 1:
            self.direction = DIRECTIONS['DEFAULT']
            self.path = []
            return

        # Calculate direction with edge wrapping
        next_move = self.path[1]
        if next_move[0] == (self.head[0] - 1) % map_size[0]:
            self.direction = DIRECTIONS['LEFT']
        elif next_move[0] == (self.head[0] + 1) % map_size[0]:
            self.direction = DIRECTIONS['RIGHT']
        elif next_move[1] == (self.head[1] - 1) % map_size[1]:
            self.direction = DIRECTIONS['UP']
        elif next_move[1] == (self.head[1] + 1) % map_size[1]:
            self.direction = DIRECTIONS['DOWN']

    def add_to_open(self, search_tree, neighbors, strategy="bfs"):
        if strategy == "bfs":
            search_tree.nodes.extend(neighbors)
        elif strategy == "dfs":
            search_tree.nodes = neighbors + search_tree.nodes
        elif strategy == "ucs":
            search_tree.nodes.extend(neighbors)
            search_tree.nodes.sort(key=lambda node: node.cost)
    
    # Find path to the closest food using BFS with clear visited tracking
    def find_path_to_food(self, walls, food, superfood, enemy):
        start = Node(self.head[0], self.head[1])
        search_tree = SearchTree(start)
        search_tree.visited.add((start.x, start.y))

        target_food = {**food, **superfood}  # Combine both food types

        while search_tree.nodes:
            current_node = search_tree.nodes.pop(0)
            current_pos = (current_node.x, current_node.y)

            # Check if we've found food at the current node
            if current_pos in target_food:
                return current_node.get_path()  # Return path to food

            # Explore neighbors
            neighbors = current_node.get_neighbors(map_size, self.traverse, walls, self.body_set, enemy.body_set)
            # Print head neighbors
            if current_pos == tuple(self.head):
                print(f"Head neighbors: {neighbors}")

            valid_neighbors = []

            for neighbor in neighbors:
                neighbor_pos = (neighbor.x, neighbor.y)

                # Skip visited nodes
                if neighbor_pos in search_tree.visited:
                    continue

                # Skip blocked nodes
                if neighbor_pos in walls:
                    continue

                # Add valid neighbors to the search tree
                valid_neighbors.append(neighbor)
                search_tree.visited.add(neighbor_pos)

            self.add_to_open(search_tree, valid_neighbors, "bfs")

        print("No path found to food")
        return []

    # Explore unvisited or least-recently visited tiles based on cooldown values, prioritizing zero cooldown
    def explore_unvisited(self, walls, enemy):
        # Update the path by removing the first element (current head position)
        if self.path:
            print("Updating path: ", self.path)
            self.path.pop(0)

        # Check if the updated path is still valid
        if self.path and len(self.path) > 1:
            print("Continuing with the current path, ", self.path)
            return self.path

        start = Node(self.head[0], self.head[1])
        search_tree = SearchTree(start)
        search_tree.visited.add((start.x, start.y))

        best_path = []
        lowest_cooldown = float('inf')

        while search_tree.nodes:
            current_node = search_tree.nodes.pop(0)
            current_pos = (current_node.x, current_node.y)

            # Get cooldown value for the current position
            cooldown = self.cooldown_map.get(current_pos, 0)

            # Look for tiles with lowest cooldown possible
            if cooldown == 0 and current_pos not in self.body_set:
                print("Found zero cooldown tile at ", current_pos)
                return current_node.get_path()
            elif cooldown < lowest_cooldown:
                lowest_cooldown = cooldown
                best_path = current_node.get_path()

            # Explore neighbors
            neighbors = current_node.get_neighbors(map_size, self.traverse, walls, self.body_set, enemy.body_set)
            valid_neighbors = []

            for neighbor in neighbors:
                neighbor_pos = (neighbor.x, neighbor.y)

                # Skip visited nodes
                if neighbor_pos in search_tree.visited:
                    continue

                # Skip walls
                if neighbor_pos in walls:
                    continue

                # Add valid neighbors to the search tree
                valid_neighbors.append(neighbor)
                search_tree.visited.add(neighbor_pos)

            self.add_to_open(search_tree, valid_neighbors, "bfs")

        if best_path:
            print("Path found to unvisited tiles: ", best_path)
            return best_path
        print("No path found to unvisited tiles")
        return []

async def agent_loop(server_address="localhost:8000", agent_name="student"):
    async with websockets.connect(f"ws://{server_address}/player") as websocket:
        # Receive information about static game properties
        await websocket.send(json.dumps({"cmd": "join", "name": agent_name}))

        SCREEN = pygame.display.set_mode((299, 123))
        SPRITES = pygame.image.load("data/pad.png").convert_alpha()
        SCREEN.blit(SPRITES, (0, 0))
        
        global map_size, start_time

        # Get the initial state of the game
        state = json.loads(await websocket.recv())
        map_size = tuple(state['size'])
        walls = set()
        food = {}
        superfood = {}
        
        snake, enemy = None, None

        # Get the initial map data
        walls, food, superfood = get_map_data(state, walls, food, superfood, snake, enemy)
        while True:
            try:
                # Receive the current state of the game
                state = json.loads(await websocket.recv())
                start_time = time.time()
                
                # Initialize the snake
                if snake == None:
                    snake = Snake(state['name'], state['body'][0])
                    enemy = Snake("Enemy")

                # Check if the game is over by checking if there's a body in the state
                if 'body' not in state:
                    print("Game over.")
                    # Display the leaderboard
                    state = json.loads(await websocket.recv())
                    print(f"Leaderboard: {state['highscores']}")
                    return
                    
                # Update the walls, food, and superfood dictionaries
                walls, food, superfood = get_map_data(state, walls, food, superfood, snake, enemy)

                # Move the snake
                snake.move(walls, food, superfood, enemy)

                # Display the map
                display_map(state, snake, walls, food, superfood, enemy)

                # Get the next direction and send it
                await websocket.send(json.dumps({"cmd": "key", "key": snake.direction}))

            except websockets.exceptions.ConnectionClosedOK:
                print("Server has disconnected.")
                return
            pygame.display.flip()

# Update map data based on initial state or current state with cooldown tracking
def get_map_data(state, walls, food, superfood, snake, enemy):
    # Initialize map data if it's the initial state
    if 'map' in state: 
        print("Initializing map data.")
        for x in range(map_size[0]):
            for y in range(map_size[1]):
                if state['map'][x][y] == TILES['EMPTY']:
                    pass
                elif state['map'][x][y] == TILES['WALL']:
                    walls.add((x, y))
                elif state['map'][x][y] == TILES['FOOD']:
                    food[(x, y)] = TILES['FOOD']
                elif state['map'][x][y] == TILES['SUPERFOOD']:
                    superfood[(x, y)] = TILES['SUPERFOOD']
        return walls, food, superfood    
    
    # Update snake body
    snake.update_body(state['body'])

    # Update snake traversal mode
    snake.traverse = state['traverse']

    # Update sight and apply cooldown for new empty tiles
    cooldown_value = (map_size[0] * map_size[1]) // (snake.sight_range * 2)
    for x, y_dict in state['sight'].items():
        for y, tile in y_dict.items():
            pos = (int(x), int(y))
            if tile == TILES['FOOD']:
                food[pos] = tile
            elif tile == TILES['SUPERFOOD']:
                superfood[pos] = tile
            elif tile == TILES['SNAKE_BODY'] and pos not in snake.body_set: # Spoted enemy
                enemy.body.append(pos)
            elif tile == TILES['EMPTY']:
                # If a previous enemy body was there, remove it
                if pos in enemy.body:
                    enemy.body.remove(pos)
                if pos not in snake.cooldown_map:
                    snake.cooldown_map[pos] = cooldown_value
    
    # Remove food that has been eaten
    if tuple(snake.head) in food:
        food.pop(tuple(snake.head))
    elif tuple(snake.head) in superfood:
        superfood.pop(tuple(snake.head))

    # Decrement cooldown for each tile
    snake.decrement_cooldown()

    return walls, food, superfood

# Display map with snake, path, food, and cooldown tiles
def display_map(state, snake, walls, food, superfood, enemy):
    bars = "X" * map_size[0] * 2 
    #print("\033[H\033[J")
    print(bars)
    
    for y in range(map_size[1]):
        for x in range(map_size[0]):
            pos = (x, y)
            if pos in snake.body_set:
                if pos == tuple(snake.head):
                    print("\033[1;36;40m██\033[0m", end="") # Head is cyan
                else:
                    print("\033[1;32;40m██\033[0m", end="") # Body is green
            elif pos in enemy.body_set:
                print("\033[1;34;40m██\033[0m", end="") # Enemy body is blue
            elif pos in walls:
                print("\033[1;37;40m██\033[0m", end="") # Walls are white
            elif pos in food:
                print("\033[1;31;40m██\033[0m", end="") # Food is red
            elif pos in superfood:
                print("\033[1;33;40m██\033[0m", end="") # Superfood is yellow
            elif pos in snake.path:
                print("\033[1;35;40m██\033[0m", end="") # Path is magenta
            elif pos in snake.cooldown_map:
                print("\033[1;30;40m██\033[0m", end="") # Cooldown tiles are black
            else:
                print("  ", end="") # Empty tiles
        print()
    print(bars)
    print(f"Snake {state['name']} - T[{state['traverse']}] Score: {state['score']} Size: {snake.length}\nSteps: {state['step']}\nPath: {snake.path}\nBody: {snake.body}")
    print(f"Food: {food}\nSuperfood: {superfood}")
    # Neighboards of head
    print(f"Neighbors: {Node(snake.head[0], snake.head[1]).get_neighbors(map_size, state['traverse'], walls, snake.body_set, enemy.body_set)}")
    print("Move: {} \n\n\n".format(snake.direction))
    print("Time: ", time.time() - start_time)


# The following code initiates the agent
loop = asyncio.get_event_loop()
SERVER = os.environ.get("SERVER", "localhost")
PORT = os.environ.get("PORT", "8000")
NAME = os.environ.get("NAME", "Cerqueira")
loop.run_until_complete(agent_loop(f"{SERVER}:{PORT}", NAME))

"""
STATE initial: {
'size': [48, 24],
'map': [[0,1,2,...], [0,1,2,...], ...], ...], 
'fps': 1,
'timeout': 3000,
'level': 1}

State playing: {
'players': ['Cerqueira'],
'step': 1,
'timeout': 3000,
'ts': '2024-11-01T19:23:42.383536',
'name': 'Cerqueira',
'body': [[x1, y1], [x2, y2], ...],
'sight': {'x1': {'y1': value}, 'x2': {'y2': value, ...}, ...},
'score': 0,
'range': 3,
'traverse': True}

STATE dead info:{
'players': ['Cerqueira'],
'step': 3,
'timeout': 3000,
'ts': '2024-11-01T19:33:54.182823'}

STATE leaderboard:
{'highscores': [['cerqueira-fed', 79], ['cerqueira-fed', 62], ['cerqueira-fed', 52], ['cerqueira-fed', 37], ['cerqueira-fed', 33], ['cerqueira-fed', 32], ['cerqueira-fed', 29], ['cerqueira-fed', 17], ['cerqueira-fed', 16], ['Cerqueira', 15]]}

"""