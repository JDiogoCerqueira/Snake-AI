import asyncio
import json
import os
import time

import websockets


# TODO LIST
# 2. Make sure the snake doesn't put itself in a dead end
#   - Check if there's a path out of the dead end before moving
# 3. Take into account if the body is going to be out of the way by the time the head gets there
# 4. Sometimes, best path to explore only has one tile
#   - This makes snake collide with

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

    @property
    def get_position(self):
        return self.x, self.y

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
        self.unexplored_limit = 50
        self.illegal_moves = set()

    @property
    def head(self):
        return self.body[0]
    
    @property
    def body_set(self):
        return set(map(tuple, self.body))
    
    @property
    def length(self):
        return len(self.body)
    
    """
    !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
    !!!!!!!!!!!!!!!!! Still needs work !!!!!!!!!!!!!!!!!
    !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
    """
    # Check if the current path leads to a dead-end
    def is_dead_end(self, walls, body_set, enemybody_set):
        map_copy = [[0] * map_size[1] for _ in range(map_size[0])]
        
        # Copy the map with walls and body
        if not self.traverse:
            for x, y in walls: 
                map_copy[x][y] = 1
        for x, y in body_set:    
            map_copy[x][y] = 1
        for x, y in enemybody_set:
            map_copy[x][y] = 1

        # Perform flood fill from the next head position
        return not self.flood_fill(self.path[1], map_copy, self.traverse)

    """
    !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
    !!!!!!!!!!!!!!!!! Still needs work !!!!!!!!!!!!!!!!!
    !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
    """
    # Perform flood fill to check if there is any open space reachable from start
    # If the flood area is lesser than the snake size, we can't go there
    # Flood starts at the end of the path
    def flood_fill(self, start, map_copy, traverse):
        stack = [start]
        visited = set()
        visited.add(start)  # Marca a posição inicial como visitada
        open_space_count = 0  # Conta a quantidade de células livres

        while stack:
            x, y = stack.pop()
            open_space_count += 1

            # Adiciona vizinhos
            for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                nx, ny = x + dx, y + dy
                if traverse:
                    nx, ny = nx % map_size[0], ny % map_size[1]
                else:
                    if nx < 0 or nx >= map_size[0] or ny < 0 or ny >= map_size[1]:
                        continue

                # Verifica se a célula é livre e não visitada
                if map_copy[nx][ny] == 0 and (nx, ny) not in visited:
                    visited.add((nx, ny))
                    stack.append((nx, ny))

        # Retorna True se o espaço livre é suficiente para o corpo do snake
        return open_space_count >= len(self.body)


    # Find what the next move should be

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
        # Unstable
        if self.path is None or len(self.path) < 2:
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

    # Find a valid move that does not lead to a collision.        
    def find_valid_move(self, walls, enemy):            
            head_node = Node(self.head[0], self.head[1])
            valid_moves = [move for move in head_node.get_neighbors(map_size, self.traverse,
                                                                    walls, self.body_set, enemy.body_set)
                            if (move.x, move.y) not in self.illegal_moves]
            if valid_moves:
                print("Valid moves found ", valid_moves[0])
                return [self.head, (valid_moves[0].x, valid_moves[0].y)]
            
            else:
                print("No valid moves found")
                return [self.head]  # No valid move found, stay in the current position

    # Reset the list of illegal moves
    def reset_illegal_moves(self):
        # Clear the list every few moves or under certain conditions
        if len(self.illegal_moves):
            self.illegal_moves.clear()

    # Check if the snake can move along the path
    def can_move(self, path, walls, body_set, enemybody_set):
        curr_tile = tuple(path[0])
 
        for i in range(1, len(path)):
            next_tile = tuple(path[i])

            # Current tile can't traverse to the next tile
            if not self.traverse:
                if next_tile in walls:
                    return False
                # Current tile in an edge and next tile is out of bounds
                if curr_tile[0] == 0 and next_tile[0] == map_size[0] - 1:
                    return False
                if curr_tile[0] == map_size[0] - 1 and next_tile[0] == 0:
                    return False
                if curr_tile[1] == 0 and next_tile[1] == map_size[1] - 1:
                    return False
                if curr_tile[1] == map_size[1] - 1 and next_tile[1] == 0:
                    return False

            # Current tile is a body or enemy body
            if next_tile in body_set or next_tile in enemybody_set:
                return False

            # Iterate to the next tile
            curr_tile = next_tile

        return True

    # Check if the previous exploration path is still valid
    def continue_path(self, walls, body_set, enemybody_set):
        # Path has valid proportions
        if self.path and len(self.path) > 1:    # Path has at least 2 elements, head and next move
            # Head is at the start of the path
            if tuple(self.head) == self.path[0]:
                # Check if the path is blocked
                for i in range(1, len(self.path)):
                    if self.can_move(self.path, walls, body_set, enemybody_set):
                        print("Valid tile at ", self.path[i])
                        continue    # Path is still valid
                    print("Path blocked at ", self.path[i-1], self.path[i])
                    return False
                print("Path is still valid")
                return True
            print("Head is not at the start of the path ", self.head, self.path[0])
            
        print("Path is invalid")
        return False
    
    # Determine the next move
    def move(self, walls, food, superfood, enemy):
        # Reset the list of illegal moves
        self.reset_illegal_moves()

        # 1. Has to see if there's food
        #   1.1 If there's food, find a path to it
        #   1.1.1 If there's no path to food, explore the map
        # 2. Explore the map
        #   2.1 Is there a valid path already in place?
        #   2.2 If not, explore the map
        # 3. Check if the next move leads to a dead end
        #   3.1 If it does, mark the next move as illegal and find an alternative path
        # 4. Repeat the process until a valid path is found
        # 5. Update the direction

        # If there's food, try finding a path to it
        if food or superfood:
            print("Finding path to food")
            self.path = self.find_path_to_food(walls, food, superfood, enemy)

        # If there's no food, explore the map
        if not self.path or not self.continue_path(walls, self.body_set, enemy.body_set):
            print("Exploring unvisited tiles")
            self.path = self.explore_unvisited(walls, enemy)

        # Check if the next move leads to a dead end
        if self.path and len(self.path) > 1:
            if self.is_dead_end(walls, self.body_set, enemy.body_set):
                # Mark the next move as illegal and find an alternative path
                self.illegal_moves.add(self.path[1])
                print("Next move leads to a dead end, finding alternative path")
                self.path = []
                self.path = self.explore_unvisited(walls, enemy)
            else:
                print("Looking good, moving to next tile")
                self.update_direction()
                return
        else:
            print("No valid path found, avoiding collision")
            self.path = self.find_valid_move(walls, enemy)
            print("New path: ", self.path)
            # Dead end detection
            if self.path and len(self.path) > 1:
                if self.is_dead_end(walls, self.body_set, enemy.body_set):
                    # Mark the next move as illegal and find an alternative path
                    self.illegal_moves.add(self.path[1])
                    print("Next move leads to a dead end, finding alternative path")
                    self.path = []
                    self.path = self.explore_unvisited(walls, enemy)
                else:
                    print("Looking good, moving to next tile")
                    self.update_direction()
                    return

    
    def add_to_open(self, search_tree, neighbors, strategy="bfs"):
        if strategy == "bfs":
            search_tree.nodes.extend(neighbors)
        elif strategy == "dfs":
            search_tree.nodes = neighbors + search_tree.nodes
        elif strategy == "ucs":
            search_tree.nodes.extend(neighbors)
            search_tree.nodes.sort(key=lambda node: node.cost)
    
    # Find path to the closest food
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
                print("Path found to food")
                return current_node.get_path()  # Return path to food

            # Explore neighbors
            neighbors = current_node.get_neighbors(map_size, self.traverse, walls, self.body_set, enemy.body_set)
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
            print("Updated path: ", self.path)

        # Check if the updated path is still valid
        if self.continue_path(walls, self.body_set, enemy.body_set):
            print("Continuing path: ", self.path)
            return self.path

        time_to_explore = time.time()
        
        start = Node(self.head[0], self.head[1])
        search_tree = SearchTree(start)
        search_tree.visited.add((start.x, start.y))

        best_path = []
        lowest_cooldown = float('inf')
        max_distance = 0    # Furthest distance from a cooldown zone

        visited = set()     # Keep track of visited nodes
        while search_tree.nodes:
            current_node = search_tree.nodes.pop(0)
            current_pos = (current_node.x, current_node.y)

            # Check if the time limit has been reached
            if time.time() - start_time > time_limit:
                break

            # Skip already visited nodes
            if current_pos in visited:
                continue

            visited.add(current_pos)

            # Get cooldown value for the current position
            cooldown = self.cooldown_map.get(current_pos, 0)

            # Get the distance from the current position to the nearest cooldown zone
            distance = min([abs(current_pos[0] - x) + abs(current_pos[1] - y) for x, y in self.cooldown_map.keys()]) if self.cooldown_map else 0

            # Look for tiles with lowest cooldown and furthest distance from cooldown zones
            if cooldown < lowest_cooldown or (cooldown == lowest_cooldown and distance > max_distance):
                best_path = current_node.get_path()
                lowest_cooldown = cooldown
                max_distance = distance

            # Count the number of unexplored blocks in the path
            unexplored_count = sum(1 for pos in best_path if pos not in self.cooldown_map)

            # Stop the search if the limit is reached
            if unexplored_count > self.unexplored_limit:
                break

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
            print("Time to explore: ", time.time() - time_to_explore)
            return best_path
        print("No path found to unvisited tiles")
        print("Time to explore: ", time.time() - time_to_explore)
        return []

async def agent_loop(server_address="localhost:8000", agent_name="student"):
    async with websockets.connect(f"ws://{server_address}/player") as websocket:
        # Receive information about static game properties
        await websocket.send(json.dumps({"cmd": "join", "name": agent_name}))

        global map_size, start_time, fps, time_limit, start_time

        # Get the initial state of the game
        state = json.loads(await websocket.recv())
        fps = state['fps']
        time_limit = 0.4 * (1 / fps)# Time limit for pathfinding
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
                
                # Send the next direction
                await websocket.send(json.dumps({"cmd": "key", "key": snake.direction}))
                print("Time: ", time.time() - start_time, " \n\n\n")
                if time.time() - start_time > 1/fps:
                    print("Time limit exceeded <%f>s" % (1/fps))
                
    
                
            except websockets.exceptions.ConnectionClosedOK:
                print("Server has disconnected.")
                return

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
    cooldown_value = map_size[0] * map_size[1]  // snake.sight_range ** 2 * 2
    for x, y_dict in state['sight'].items():
        for y, tile in y_dict.items():
            pos = (int(x), int(y))
            # Food found
            if tile == TILES['FOOD']:
                food[pos] = tile
            # Superfood found
            elif tile == TILES['SUPERFOOD']:
                superfood[pos] = tile
            # Enemy body found
            elif tile == TILES['SNAKE_BODY'] and pos not in snake.body_set:
                enemy.body.append(pos)
            # Empty tiles and walls are equally treated, except for when traversing
            elif tile == TILES['EMPTY'] or tile == TILES['WALL']:
                # Enemy gone
                if pos in enemy.body_set:
                    enemy.body.remove(pos)
                # Food gone
                if pos in food:
                    food.pop(pos)
                # Superfood gone
                if pos in superfood:
                    superfood.pop(pos)

            # Apply cooldown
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
    if state['traverse']:
        bars = "O" * (map_size[0] * 2 + 2)
    else:
        bars = "X" * (map_size[0] * 2 + 2)
    
    # print("\033[H\033[J")
    print(bars) 
    
    for y in range(map_size[1]):
        if state['traverse']:
            print("O", end="")  # Print "O" at the left side
        else:
            print("X", end="")  # Print "X" at the left side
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
                print("\033[91m██\033[0m", end="")
            else:
                print("  ", end="") # Empty tiles
        if state['traverse']:
            print("O", end="")  # Print "O" at the left side
        else:
            print("X", end="")  # Print "X" at the left side
        print()
    print(bars)
    print(f"Snake {state['name']} - T[{state['traverse']}] Score: {state['score']} Size: {snake.length}\nSteps: {state['step']} - Sig_Range: {state['range']} - Cooldown: {min(snake.cooldown_map.values())}\nPath: {snake.path}\nBody: {snake.body}")
    print(f"Food: {food}\nSuperfood: {superfood}")
    # Neighboards of head
    print(f"Neighbors: {Node(snake.head[0], snake.head[1]).get_neighbors(map_size, state['traverse'], walls, snake.body_set, enemy.body_set)}")
    print("Move: {}".format(snake.direction))
    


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

""" Backup code
    def move(self, walls, food, superfood, enemy):
        # Reset the list of illegal moves
        self.reset_illegal_moves()

        # If there's food, try finding a path to it
        if food or superfood:
            print("Finding path to food")
            self.path = self.find_path_to_food(walls, food, superfood, enemy)
        
        if not self.path:
            # If there's no food, explore the map
            print("Exploring unvisited tiles")
            self.path = self.explore_unvisited(walls, enemy)

        # Check if the next move leads to a dead end
        if self.path and len(self.path) > 1:
            if self.is_dead_end(walls, self.body_set, enemy.body_set):
                # Mark the next move as illegal and find an alternative path
                self.illegal_moves.add(self.path[1])
                print("Next move leads to a dead end, finding alternative path")
                self.path = []
                self.path = self.explore_unvisited(walls, enemy)
            else:
                print("Looking good, moving to next tile")
                self.update_direction()
                return
        else:
            print("No valid path found, avoiding collision")
            self.path = self.find_valid_move(walls, enemy)
            print("New path: ", self.path)
            # Dead end detection
            if self.path and len(self.path) > 1:
                if self.is_dead_end(walls, self.body_set, enemy.body_set):
                    # Mark the next move as illegal and find an alternative path
                    self.illegal_moves.add(self.path[1])
                    print("Next move leads to a dead end, finding alternative path")
                    self.path = []
                    self.path = self.explore_unvisited(walls, enemy)
                else:
                    print("Looking good, moving to next tile")
                    self.update_direction()
                    return

        self.update_direction()
        return
"""