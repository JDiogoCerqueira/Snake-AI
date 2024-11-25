import asyncio, json, os, time, websockets
from typing import List, Tuple, Dict, Set, Any, Type, Optional, Union

# TODO LIST

# Map-related constants
TILES = {'EMPTY': 0, 'WALL': 1, 'FOOD': 2, 'SUPERFOOD': 3, 'SNAKE_BODY': 4}
DIRECTIONS = {'UP': 'w', 'DOWN': 's', 'LEFT': 'a', 'RIGHT': 'd', 'DEFAULT': ''}

class SearchTree:
    def __init__(self, root: Type['Node']):
        self.root: 'Node' = root                    # Root node
        self.nodes: List[Type['Node']] = [root]     # List of nodes
        self.visited: Set[Tuple[int, int]] = set()  # Set of visited nodes

    @property
    def length(self):
        return len(self.nodes)

    def get_path(self, x: int, y: int) -> Optional[List[Tuple[int, int]]]:
        node = self.get_node(x, y)
        if node:
            return node.get_path()
        return None
    
    def __str__(self):
        return f"Tree with {len(self.nodes)} nodes"
    
    def __repr__(self):
        return self.__str__()
    
class Node:
    def __init__(self, x: int, y: int, parent: Type['Node']=None, cost: int=0):
        self.x, self.y = x, y   # Position
        self.parent = parent    # Parent node
        self.g_cost = 0         # Cost from start to current node
        self.h_cost = 0         # Cost from current node to goal

    @property
    def position(self):
        return self.x, self.y
    
    @property
    def f_cost(self):
        return self.g_cost + self.h_cost

    # Manhanttan distance heuristic
    def manhattan_distance(self, goal: Tuple[int, int], wrap: bool=False
                           ) -> int:
        if wrap:
            return  min(abs(self.x - goal[0]), abs(self.x + map_size[0] - goal[0])) + \
                    min(abs(self.y - goal[1]), abs(self.y + map_size[1] - goal[1])) # Min(x, 48-x) + Min(y, 24-y)
        else:
            return abs(self.x - goal[0]) + abs(self.y - goal[1])
    
    # Get neighbors of the current node
    def get_neighbors(self, traverse: bool, avoid_food: Dict[Tuple[int, int], int] = {}
                      ) -> List[Tuple[int, int]]:
        neighbors = []
        for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            if traverse:
                x, y = (self.x + dx) % map_size[0], (self.y + dy) % map_size[1] # Edge wrapping
                # Example: ((0, 0) + (-10, 0)) % (48, 24) = (38, 0)
            else:
                x, y = self.x + dx, self.y + dy
                if x < 0 or x >= map_size[0] or y < 0 or y >= map_size[1]:      # Out of bounds
                    continue
                
            neighbor_pos = (x, y)

            # Skip invalid positions
            if (not traverse and neighbor_pos in walls) or \
               neighbor_pos in snake.body_set or \
               neighbor_pos in snake.enemy_body_set or \
               neighbor_pos in avoid_food:
                continue
                
            neighbors.append((x, y))
        return neighbors

    # Get the path from the current node to the root
    def get_path(self) -> List[Tuple[int, int]]:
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
    def __init__(self, name: str, body: List[List[int]] = [-1, -1]):
        self.name: str = name                               # Snake name
        self.body: List[List[int]] = [body]                 # Snake body
        self.direction: str = DIRECTIONS['RIGHT']           # Initial direction
        self.score: int = 0                                 # Score
        self.alive: bool = True                             # Snake is alive
        self.sight_range: int = 3                           # Sight range
        self.path: List[Tuple[int, int]] = []               # Path to follow
        self.cached_path: List[Tuple[int, int]] = []        # Cached path
        self.traverse: bool = True                          # Traverse mode
        self.cooldown_map: Dict[Tuple[int, int], int] = {}  # {pos: cooldown}
        self.unexplored_limit: int = 100                    # Limit of unexplored tiles
        self.illegal_moves: Set[Tuple[int, int]] = set()    # Set of illegal moves
        self.enemy_positions_age: \
                Dict[Tuple[int, int], int] = {}             # {pos: age}

    @property
    def head(self):
        return self.body[0]
    
    @property
    def body_set(self):
        return set(map(tuple, self.body))

    @property
    def enemy_body_set(self):
        return set(self.enemy_positions_age.keys())
    
    @property
    def length(self):
        return len(self.body)

    @property
    def age_limit(self):
        return self.length * 0.75

    # Remove old enemy positions
    def update_enemy_positions_age(self, frame: int):
        for pos in list(self.enemy_positions_age.keys()):
            if self.enemy_positions_age[pos] < frame - self.age_limit:
                self.enemy_positions_age.pop(pos)

    # Add the enemy body to the enemy_positions_age dictionary
    def add_enemy_body(self, pos: Tuple[int, int], frame: int):
        self.enemy_positions_age[pos] = frame

    # Remove the enemy body from the enemy_positions_age dictionary
    def remove_enemy_body(self, pos: Tuple[int, int]):
        self.enemy_positions_age.pop(pos)
        
    # Check if the current path leads to a dead-end
    def is_dead_end(self) -> bool:
        # If path is invalid or too short, it's not a dead end
        if not self.path or len(self.path) < 2:
            return False
        
        map_copy = [[0] * map_size[1] for _ in range(map_size[0])]
        
        # Copy the map with walls and body
        if not self.traverse:
            for x, y in walls: 
                map_copy[x][y] = 1
        for x, y in self.body_set:
            map_copy[x][y] = 1
        for x, y in self.enemy_body_set:
            map_copy[x][y] = 1

        # Perform flood fill from the next position
        return not self.flood_fill(self.path[1], map_copy)

    # Perform flood fill to check if there is any open space reachable from start
    # If the flood area is lesser than the snake size, we can't go there
    # Flood starts at the end of the path
    def flood_fill(self, start: Tuple[int, int],
                   map_copy: List[List[int]]) -> bool:
        
        stack = [start]
        visited = set()
        visited.add(start)      # Marca a posição inicial como visitada
        open_space_count = 0    # Conta a quantidade de células livres

        while stack:
            x, y = stack.pop()
            open_space_count += 1

            # Check neighbors
            for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                nx, ny = x + dx, y + dy
                if self.traverse:
                    nx, ny = nx % map_size[0], ny % map_size[1]
                else:
                    if nx < 0 or nx >= map_size[0] or ny < 0 or ny >= map_size[1]:
                        continue

                # If the cell is empty and not visited, add it to the stack
                if map_copy[nx][ny] == 0 and (nx, ny) not in visited:
                    visited.add((nx, ny))
                    stack.append((nx, ny))

        # Retorna True se o espaço livre é suficiente para o corpo do snake
        return open_space_count >= len(self.body)

    # Update the cooldown values for each tile
    def decrement_cooldown(self, food_eaten: bool = False):
        if food_eaten:
            # Soft reset cooldown values:
            #   subracting 25% of the current cooldown value
            #   will remove the lower 25% marks
            for tile in list(self.cooldown_map.keys()):
                self.cooldown_map[tile] = max(1, int(self.cooldown_map[tile] * 0.75))

        # Decrement cooldown values and remove tiles with expired cooldown
        for tile, cooldown in list(self.cooldown_map.items()):
            if cooldown > 1:
                self.cooldown_map[tile] -= 1
            else:
                self.cooldown_map.pop(tile)

    # Update the snake's body with the information from the server
    def update_body(self, body: List[Tuple[int, int]]):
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
    def find_valid_move(self) -> List[Tuple[int, int]]:

        valid_moves = [ move for move in
                        Node(self.head[0], self.head[1]).
                        get_neighbors(self.traverse)
                        if move not in self.illegal_moves]
        
        if valid_moves:
            print("Valid moves found ", valid_moves[0])
            return [self.head, valid_moves[0]]
        
        else:
            print("No valid moves found")
            return [self.head]  # No valid move found, stay in the current position

    # Reset the list of illegal moves
    def reset_illegal_moves(self):
        if len(self.illegal_moves):
            self.illegal_moves.clear()

    # Check if the snake can move along the path
    def can_move(self) -> bool:
        curr_tile = tuple(self.path[0])
    
        for i in range(1, len(self.path)):
            next_tile = tuple(self.path[i])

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
            else:
                # In traverse mode, check if movement is to adjacent tile or valid edge crossing
                dx = min((next_tile[0] - curr_tile[0]) % map_size[0], 
                        (curr_tile[0] - next_tile[0]) % map_size[0])
                dy = min((next_tile[1] - curr_tile[1]) % map_size[1],
                        (curr_tile[1] - next_tile[1]) % map_size[1])
                if dx + dy != 1:  # Movement must be to adjacent tile (including edge wrapping)
                    return False

            # Current tile is a body or enemy body
            if next_tile in self.body_set or next_tile in self.enemy_body_set:
                return False

            # Iterate to the next tile
            curr_tile = next_tile

        return True

    # Check if the previous exploration path is still valid
    def continue_path(self) -> bool:
        # 1. Path has valid proportions
        # 2. Head is at the start of the path
        # 3. Check if the path is blocked

        # Check if the path is valid
        if self.path and len(self.path) > 1:        # 1.
            if tuple(self.head) == self.path[0]:    # 2.
                for i in range(1, len(self.path)):
                    if self.can_move():             # 3.
                        continue
                    print("Path blocked at ", self.path[i-1], self.path[i])
                    return False
                print("Path is still valid")
                return True
            print("Head is not at the start of the path ", tuple(self.head), self.path[0])
            
        print("Path is invalid")
        return False
    
    # Determine the next move
    def move(self):
        # Reset the list of illegal moves
        self.reset_illegal_moves()

        self.cached_path: List[Tuple[int, int]] = self.path

        # Pathfinding to food
        if food or superfood:
            print("Finding path to food")
            self.path = self.find_path_to_food()
            if not self.path:
                print("No path found to food")
                self.path = self.cached_path    # Restore the cached path

        # If there's no path to follow, find a new one
        if not self.continue_path():
            print("Exploring unvisited tiles")
            self.path = self.explore_unvisited_with_probability()

        # Dead end detection
        while self.is_dead_end():
            # Mark the next move as illegal and find an alternative path
            self.illegal_moves.add(self.path[-1])
            print(f"Dead end detected, illegal moves ({len(self.illegal_moves)}): {self.illegal_moves}")
            self.path = self.explore_unvisited()
            if not self.path or len(self.path) < 2:
                print("Stuck in a dead end")
                break
            
        # Move to the next tile
        if self.path and len(self.path) > 1:
            self.update_direction()
            return
        
        # If no path is found, find a valid move
        print("No path found, finding a valid move")
        self.path = self.find_valid_move()
        self.update_direction()

    # Add neighbors to the search tree based on the search strategy
    def add_to_open(self, search_tree: 'SearchTree', neighbors: List['Node'], strategy: str):
        if strategy == "bfs":
            search_tree.nodes.extend(neighbors)
        elif strategy == "dfs":
            search_tree.nodes = neighbors + search_tree.nodes
        elif strategy == "ucs":
            search_tree.nodes.extend(neighbors)
            search_tree.nodes.sort(key=lambda node: node.cost)

    # Find path to the closest food
    def find_path_to_food(self) -> List[Tuple[int, int]]:
        start_pos = self.head
    
        target_food: Dict[Tuple[int, int], int] = {}    # {food_pos: food_type}
        avoid_food: Dict[Tuple[int, int], int] = {}     # {food_pos: food_type}
        
        # Determine which food to target based on sight range
        if self.sight_range < 4:        # Eat everything
            target_food = {**food, **superfood}
        elif self.sight_range in {4, 5} \
            and not self.traverse:      # Ignore superfood
            target_food = {**food}
        elif self.sight_range == 6:     # Eat food only
            target_food = {**food}
            avoid_food = {**superfood}

        # No food to target        
        if not target_food:
            return []
        
        # Find closest food using A*
        shortest_path: List[Tuple[int, int]] = []
        shortest_length = float('inf')
        
        for food_pos in target_food:
            path =self.astar_search_food(start_pos, food_pos, avoid_food)
            
            if path and len(path) < shortest_length:
                shortest_path = path
                shortest_length = len(path)
        
        return shortest_path

    # Explore unvisited or least-recently visited tiles based on cooldown values, prioritizing zero cooldown
    def explore_unvisited(self) -> Optional[List[Tuple[int, int]]]: # Optional means it can return None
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
            neighbors = current_node.get_neighbors(self.traverse)
            valid_neighbors = []

            for x, y in neighbors:  # neighbors are now tuples of (x,y)
                neighbor_pos = (x, y)

                # Skip visited nodes
                if neighbor_pos in search_tree.visited:
                    continue

                # Skip illegal moves
                if neighbor_pos in self.illegal_moves:
                    continue
                
                # Create a Node object for the neighbor
                neighbor_node = Node(x, y, current_node)
                
                # Add valid neighbors to the search tree
                valid_neighbors.append(neighbor_node)
                search_tree.visited.add(neighbor_pos)

            self.add_to_open(search_tree, valid_neighbors, "bfs")

        if best_path:
            print("Path found to unvisited tiles: ", best_path)
            print("Time to explore: ", time.time() - time_to_explore)
            return best_path
        print("No path found to unvisited tiles")
        print("Time to explore: ", time.time() - time_to_explore)
        return []

    # A* search algorithm
    def astar_search_food(self, start_pos: Tuple[int, int], goal_pos: Tuple[int, int],
                    avoid_food: Dict[Tuple[int, int], int]) -> List[Tuple[int, int]]:
        """A* search algorithm using SearchTree to find path to food"""
        t0 = time.time()
        
        # Initialize start node with heuristic cost
        start = Node(start_pos[0], start_pos[1])
        start.h_cost = start.manhattan_distance(goal_pos, self.traverse)
        
        # Create search tree with start node
        search_tree = SearchTree(start)
        
        # Priority queue for open nodes
        open_nodes = [start]
        
        # For efficiency, keep track of positions in open and closed sets
        open_positions = {start.position}
        closed_positions = set()
        
        while open_nodes:
            # Get node with lowest f_cost (Using f_cost and h_cost as tiebreaker)
            current = min(open_nodes, key=lambda n: (n.f_cost, n.h_cost))
            
            # Check if reached goal
            if current.position == goal_pos:
                return current.get_path()
            
            # Move current node from open to closed
            open_nodes.remove(current)
            open_positions.remove(current.position)
            closed_positions.add(current.position)
            
            # Get valid neighbors
            neighbors = current.get_neighbors(self.traverse, avoid_food)
            valid_neighbors = []
            
            for next_x, next_y in neighbors:
                neighbor_pos = (next_x, next_y)
                
                # Skip if neighbor is in closed set
                if neighbor_pos in closed_positions:
                    continue
                    
                # Create neighbor node with updated costs
                new_g_cost = current.g_cost + 1  # Cost of 1 for each step
                neighbor = Node(next_x, next_y, current, new_g_cost)
                neighbor.h_cost = neighbor.manhattan_distance(goal_pos, self.traverse)
                
                # Check if this is a better path to neighbor
                if neighbor_pos in open_positions:
                    existing_neighbor = next(n for n in open_nodes if n.position == neighbor_pos)
                    if existing_neighbor.g_cost <= new_g_cost:
                        continue
                        
                    # Found a better path, remove old node
                    open_nodes.remove(existing_neighbor)
                    open_positions.remove(neighbor_pos)
                
                # Add neighbor to open nodes and search tree
                open_nodes.append(neighbor)
                open_positions.add(neighbor_pos)
                valid_neighbors.append(neighbor)
                search_tree.visited.add(neighbor_pos)
            
            # Add valid neighbors to search tree
            search_tree.nodes.extend(valid_neighbors)
            
            # Check if time limit exceeded
            if time.time() - start_time > time_limit:
                print("Time limit exceeded in A* search")
                break
        
        print("A* search time:", time.time() - t0)
        return []

    # Explore unvisited tiles with probability
    def explore_unvisited_with_probability(self) -> List[Tuple[int, int]]:
        time_to_explore = time.time()
        
        start = Node(self.head[0], self.head[1])
        start.g_cost = 0  # Steps taken
        start.h_cost = 0  # Accumulated score along path
        
        # Priority queue for open nodes
        open_nodes = [start]
        open_positions = {start.position}
        closed_positions = set()
        
        # Track best path found
        best_path = []
        best_score = float('-inf')
        
        # Keep track of which positions the snake can see through the path that is being considered
        # Initialize with the cooldown map to avoid overlap
        pos_covered_by_sight = set(self.cooldown_map.keys())
        print("Initial sight coverage: ", pos_covered_by_sight)
        while open_nodes and time.time() - start_time <= time_limit:
            # Evaluate nodes considering sight coverage
            distance_to_enemy = 0
            if self.enemy_body_set:
                distance_to_enemy = min(abs(self.head[0] - x) + abs(self.head[1] - y) for x, y in self.enemy_body_set)
            current = max(open_nodes, 
                key=lambda n: (
                    n.h_cost / (n.g_cost + 1)                                           # Base score per step
                    + 0.5 * len(get_visible_tiles(n.position) - pos_covered_by_sight)   # Bonus for new tiles seen
                    - 0.3 * len(pos_covered_by_sight & get_visible_tiles(n.position))   # Penalty for overlap
                    + 0.2 * distance_to_enemy                                           # Bonus for distance to enemy
                ))
            
            current_path = current.get_path()
            current_visible = get_visible_tiles(current.position)
            
            # Update visible tiles for this path
            new_tiles = current_visible - pos_covered_by_sight
            pos_covered_by_sight.update(new_tiles)
            
            # Update best path if better
            current_score = current.h_cost + 0.5 * len(new_tiles)
            if current_score > best_score and len(current_path) >= self.sight_range:
                best_path = current_path
                best_score = current_score
            
            # Stop if path is long enough
            if len(current_path) >= self.unexplored_limit:
                break
            
            # Move current from open to closed
            open_nodes.remove(current)
            open_positions.remove(current.position)
            closed_positions.add(current.position)
            
            # Explore neighbors
            neighbors = current.get_neighbors(self.traverse)
            
            for x, y in neighbors:
                neighbor_pos = (x, y)
                
                # Skip if closed or illegal
                if neighbor_pos in closed_positions or \
                neighbor_pos in self.illegal_moves:
                    continue
                
                # Calculate new costs
                new_g_cost = current.g_cost + 1
                position_score = self.calculate_position_score(neighbor_pos)
                new_h_cost = current.h_cost + position_score
                
                # Create or update node
                if neighbor_pos not in open_positions:
                    neighbor = Node(x, y, current, new_g_cost)
                    neighbor.h_cost = new_h_cost
                    open_nodes.append(neighbor)
                    open_positions.add(neighbor_pos)
                else:
                    # Find existing node
                    neighbor = next(n for n in open_nodes if n.position == neighbor_pos)
                    # Update if new path has better score
                    if new_h_cost > neighbor.h_cost:
                        neighbor.parent = current
                        neighbor.g_cost = new_g_cost
                        neighbor.h_cost = new_h_cost
        
        if best_path:
            print(f"Found path with total score {best_score:.3f}")
            for pos in best_path:
                print(f"Position: {pos} - Score: {self.calculate_position_score(pos):.3f}")
            print(f"Path length: {len(best_path)}")
            print(f"Average score per step: {best_score/len(best_path):.3f}")
        else:
            print("No suitable path found")
        
        print(f"Time to explore: {time.time() - time_to_explore:.3f}s")
        return best_path

    
    # Calculate the score for a given position
    def calculate_position_score(self, position: Tuple[int, int]) -> float:
        prob_score = probability_map.get(position, 0)
        cooldown = self.cooldown_map.get(position, 0)
        cooldown_score = 1 - cooldown/cooldown_value
        
        # Distance score relative to sight range
        if self.cooldown_map:
            min_dist = min(abs(position[0] - x) + abs(position[1] - y) 
                        for x, y in self.cooldown_map)
            dist_score = 1 - abs(min_dist - self.sight_range) / self.sight_range    # {0.0 <= dist_score <= 1.0}
        else:
            dist_score = 0.5
        
        # Increased exploration bonus
        explore_bonus = 0.4 if position not in self.cooldown_map else 0
        
        # Combine factors with higher weight on exploration
        # Calculate score for a position with stronger emphasis on unexplored areas
        score = (
            0.25 * prob_score -      # Food probability
            0.25 * cooldown_score +  # Cooldown penalty
            0.25 * dist_score +      # Distance from cooldown
            0.25 * explore_bonus     # Increased exploration bonus
        )
        
        return max(0.0, min(1.0, score))    # {0.0 <= score <= 1.0}

import io, sys
async def agent_loop(server_address="localhost:8000", agent_name="student"):
    async with websockets.connect(f"ws://{server_address}/player") as websocket:
        # Receive information about static game properties
        await websocket.send(json.dumps({"cmd": "join", "name": agent_name}))

        # Get the initial state of the game and initialize globals
        global snake, start_time, fps    # To modify global variables we need to declare them
        state = json.loads(await websocket.recv())
        initialize_globals(state)
        
        # Get the initial map data
        handle_new_state(state)
        
        while True:
            try:
                # Receive the current state of the game
                state = json.loads(await websocket.recv())
                start_time = time.time()

                # Initialize output buffer
                output = io.StringIO()
                sys.stdout = output

                # Initialize the snake
                if snake is None:
                    print("Initializing snake {state['body']}")
                    snake = Snake(state['name'], state['body'])
                        
                # Sync with the server, using a preemption time of 95% of the frame time
                async with asyncio.timeout(1/fps*.95):
                    # Update the map data
                    if not handle_new_state(state):
                        continue
                        
                    # Move the snake
                    snake.move()
                    if snake.path:
                        snake.path.pop(0)  # Remove the current head position to account for the next move

                    # Update move statistics
                    update_move_statistics(time.time() - start_time)
                        
                    # Display the map
                    display_map(state)

                    # Send the next direction
                    await websocket.send(json.dumps({"cmd": "key", "key": snake.direction}))
                    total_time = time.time() - start_time
                    print(f"Total time: {total_time*1000:.4f}ms\n")
                    print("*-*-"*20+"*")

            except TimeoutError:
                print("Move took too long")
                snake.find_valid_move()
                await websocket.send(json.dumps({"cmd": "key", "key": snake.direction}))
                
            except websockets.exceptions.ConnectionClosedOK:
                print("Server has disconnected.")
                avg_time, max_time, food_stats = get_statistics()
                print(f"Average move time: {avg_time}")
                print(f"Maximum move time: {max_time}")
                print(f"Food eaten: {food_stats}")
                break
            finally:
                # Output the buffer with guaranteed minimum lines
                sys.stdout = sys.__stdout__
                if output.tell() > 0:
                    output_text = output.getvalue()
                    lines = output_text.split('\n')
                    # Add padding lines if needed to reach 50 lines
                    if len(lines) < 50:
                        padding = [''] * (50 - len(lines))
                        output_text += '\n'.join(padding)
                    print(output_text)
                output.close()


                


# Global variables
# Map-related globals
walls: Set[Tuple[int, int]]                         # Set of wall positions
map_size: Tuple[int, int]                           # Map dimensions

# Game-related globals
fps: int                                            # Frames per second
time_limit: float                                   # Time limit for pathfinding

# Food-related globals
food: Dict[Tuple[int, int], int]                    # Dictionary of food positions and types
superfood: Dict[Tuple[int, int], int]               # Dictionary of superfood positions and types

# Snake-related globals
snake: Type['Snake']                                # Snake object

# Pathfinding-related globals
cooldown_value: int                                 # Cooldown value for each tile
probability_map: Dict[Tuple[int, int], float] = {}  # {position: probability}
MIN_PROB_THRESHOLD: float = 0.10                    # Minimum probability to consider
MAX_PROB: float = 1.0                               # Maximum probability for any position
PROB_INCREMENT: float                               # Increment value for probability

# Statistics variables
start_time: float                                   # Start time of current move
move_time: Set[float] = set()                       # Set to store move execution times
food_eaten: Dict[int, int] = {2: 0, 3: 0}           # Track food eaten by type (2:regular, 3:super)

# Initialize global variables
def initialize_globals(state: Dict[str, Any]):
    global map_size, start_time, fps, time_limit, cooldown_value, \
           walls, food, superfood, snake
    
    start_time = time.time()
    fps = state['fps']
    time_limit = 0.4 * (1 / fps)
    map_size = tuple(state['size'])
    walls = set()
    food = {}
    superfood = {}
    snake = None
    cooldown_value = map_size[0] * map_size[1]

# Update move statistics
def update_move_statistics(move_duration: float):
    global move_time
    print(f"It took {move_duration*1000:.4f}ms to move")
    move_time.add(move_duration)

# Update food statistics
def update_food_statistics(food_type: int):
    global food_eaten
    food_eaten[food_type] += 1

# Get move statistics
def get_statistics() -> Tuple[float, float, Dict[int, int]]:
    avg_move_time = sum(move_time) / len(move_time) if move_time else 0
    max_move_time = max(move_time) if move_time else 0
    return avg_move_time, max_move_time, food_eaten

# Display map with snake, path, food, and cooldown tiles
def display_map(state: Dict[str, Any]):
    dtime = time.time()
    if state['traverse']:
        bars = "O" * (map_size[0] * 2 + 2)
    else:
        bars = "X" * (map_size[0] * 2 + 2)
    
    #print("\033[H\033[J")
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
            elif pos in snake.enemy_body_set:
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
    print(f"Snake {state['name']} - T[{state['traverse']}] Score: {state['score']} Size: {snake.length}")
    print(f"Steps: {state['step']} - Sig_Range: {state['range']} - Cooldown: {cooldown_value}")
    print(f"Path: {snake.path}")
    print(f"Body: {snake.body}")
    print(f"Food: {food} - Superfood: {superfood} - Eaten: {food_eaten}")
    
    # Neighboards of head
    print(f"Neighbors: {Node(snake.head[0], snake.head[1]).get_neighbors(snake.traverse)}")
    print("Move: {}".format(snake.direction))

    print(f"Took {time.time() - dtime:.4f}s to display")

# Update data with state
def handle_new_state(state: Dict[str, Any]) -> bool:
    global walls, food, superfood, snake, map_size, cooldown_value, probability_map, PROB_INCREMENT
    
    # Game state: initial
    if state.keys() == {'size', 'map', 'fps', 'timeout', 'level'}:
        print("Initializing map data...")
        # Initialize probability map for all non-wall positions
        for x in range(map_size[0]):
            for y in range(map_size[1]):
                pos = (x, y)
                if state['map'][x][y] == TILES['WALL']:         # Wall positions
                    walls.add(pos)
                elif state['map'][x][y] == TILES['FOOD']:       # Food positions
                    food[pos] = TILES['FOOD']
                    probability_map[pos] = 0
                elif state['map'][x][y] == TILES['SUPERFOOD']:  # Superfood positions
                    superfood[pos] = TILES['SUPERFOOD']
                    probability_map[pos] = 0
                else:                                           # Empty positions
                    probability_map[pos] = MAX_PROB
        update_probability_map(state)
        PROB_INCREMENT = 1 / map_size[0] / map_size[1]
        return True
    
    # Game state: playing
    if state.keys() == {'players', 'step', 'timeout', 'ts', 'name', 'body', 'sight', 'score', 'range', 'traverse'}:
        snake.update_body(state['body'])
        snake.traverse = state['traverse']
        
        # Initialize/update seen positions for this step
        seen_positions = set()
        
        # Update sight range cooldown value
        cooldown_value = map_size[0] * map_size[1] // snake.sight_range ** 2 * 1.2

        # Reset food eaten flag
        food_gone = False
        # Handle sight data: update cooldown map, food, superfood, and enemy body
        for x, y_dict in state['sight'].items():
            for y, tile in y_dict.items():
                pos = (int(x), int(y))
                seen_positions.add(pos)
                snake.cooldown_map[pos] = cooldown_value    # Set initial cooldown value

                # Update game state based on what we see
                if tile == TILES['FOOD']:               # Food
                    food[pos] = tile
                    probability_map[pos] = 0  # Known food location
                elif tile == TILES['SUPERFOOD']:        # Superfood
                    superfood[pos] = tile
                    probability_map[pos] = 0  # Known food location
                elif tile == TILES['SNAKE_BODY']\
                    and pos not in snake.body_set:      # Enemy body
                    snake.add_enemy_body(pos, state['step'])
                    if pos in food:
                        food.pop(pos)
                    if pos in superfood:
                        superfood.pop(pos)
                    probability_map[pos] = 0
                elif tile == TILES['EMPTY']:            # Empty tile
                    if pos in snake.enemy_body_set:
                        snake.remove_enemy_body(pos)
                    probability_map[pos] = 0    # Known empty location
                    if pos in food:
                        food.pop(pos)
                        food_gone=True
                    if pos in superfood:
                        superfood.pop(pos)
                        food_gone=True
                elif tile == TILES['WALL']:             # Wall
                    if pos in snake.enemy_body_set:
                        snake.remove_enemy_body(pos)
        
        # Update enemy body positions
        snake.update_enemy_positions_age(state['step'])

        # Handle food interaction: remove food, update statistics, and decrement cooldown
        if food.pop(tuple(snake.head), None):
            update_food_statistics(TILES['FOOD'])
            snake.decrement_cooldown(food_eaten=True)
            food_gone=True
        elif superfood.pop(tuple(snake.head), None):
            update_food_statistics(TILES['SUPERFOOD'])
            snake.decrement_cooldown(food_eaten=True)
        else:
            snake.decrement_cooldown(food_eaten=False)
            
        update_probability_map(state, food_gone)
        
        return True
    
    # Game over states
    if state.keys() == {'players', 'step', 'timeout', 'ts'}:
        print("Game over")
        raise websockets.exceptions.ConnectionClosedError(1000, "Game over")
    
    if state.keys() == {'leaderboard'}:
        print("Leaderboard")
        return False
     
    print("Invalid state data:", state)
    return False

# Update probability map based on current state and sight
def update_probability_map(state: Dict[str, Any], food_gone: bool = False) -> None:
    global probability_map
    
    # Initialize probability map if empty
    if not probability_map:
        probability_map = {(x, y): MAX_PROB 
                         for x in range(map_size[0]) 
                         for y in range(map_size[1])
                         if (x, y) not in walls}
    
    # Update probability based on food eaten
    if food_gone:
        # Soft reset probability values:
        #   subracting 25% of the current probability value
        #   will remove the lower 25% marks
        for pos in probability_map:
            probability_map[pos] = max(MIN_PROB_THRESHOLD, probability_map[pos] * 0.75)
            
    # Increase probability of unseen areas
    if state.keys() == {'players', 'step', 'timeout', 'ts', 'name', 'body', 'sight', 'score', 'range', 'traverse'}:
        for pos in probability_map:
            if pos not in state['sight']:
                probability_map[pos] = min(probability_map[pos] + PROB_INCREMENT, MAX_PROB)
            if state['step'] % 100 == 0: # A new superfood appears every 100 steps
                probability_map[pos] = max(probability_map[pos] + PROB_INCREMENT*10, MAX_PROB)

# Get set of tiles visible from a position based on sight range
def get_visible_tiles(position: Tuple[int, int]) -> Set[Tuple[int, int]]:
    visible = set()
    x, y = position
    
    for dx in range(-snake.sight_range, snake.sight_range + 1):
        for dy in range(-snake.sight_range, snake.sight_range + 1):
            if dx*dx + dy*dy <= snake.sight_range*snake.sight_range:  # Circle approximation
                new_x = (x + dx) % map_size[0]
                new_y = (y + dy) % map_size[1]
                visible.add((new_x, new_y))
    
    return visible


def main():
    # Get configuration from environment variables
    server = os.environ.get("SERVER", "localhost")
    port = os.environ.get("PORT", "8000")
    name = os.environ.get("NAME", "GrandMinhoca")
    server_address = f"{server}:{port}"

    # Set up asyncio event loop
    loop = asyncio.get_event_loop()
    loop.run_until_complete(agent_loop(server_address, name))
    
    avg_time, max_time, food_stats = get_statistics()
    print(f"Average move time: {avg_time}")
    print(f"Maximum move time: {max_time}")
    print(f"Food eaten: {food_stats}")

if __name__ == "__main__":
    main()


