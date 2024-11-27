import asyncio, json, os, time, websockets, heapq
from typing import List, Tuple, Dict, Set, Any, Type, Optional, Union

# TODO LIST
# Mark unreachable foods that are on dead ends until traversal changes
# Dead-end detection works for food in dead end but not for exploration

# Map-related constants
TILES = {'EMPTY': 0, 'WALL': 1, 'FOOD': 2, 'SUPERFOOD': 3, 'SNAKE_BODY': 4}
DIRECTIONS = {'UP': 'w', 'DOWN': 's', 'LEFT': 'a', 'RIGHT': 'd', 'DEFAULT': ''}
SIGHT_AREA = {2: 13, 3: 23, 4: 41, 5: 61, 6: 85}  # {range: area}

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
    def __init__(self, x: int, y: int, parent: Type['Node']=None, g_cost: int=0):
        self.x, self.y = x, y   # Position
        self.parent = parent    # Parent node
        self.g_cost = 0         # Cost from start to current node
        self.h_cost = 0         # Cost from current node to goal
        self.score = 0          # Score of the node

    @property
    def position(self):
        return self.x, self.y
    
    @property
    def f_cost(self):
        return self.g_cost + self.h_cost

    # Manhanttan distance heuristic
    def manhattan_distance(self, goal: Tuple[int, int], wrap: bool=False) -> int:
        if wrap:
            # For wrapping maps, take the minimum distance considering wrapping
            dx = min(abs(self.x - goal[0]), 
                    abs(self.x + map_size[0] - goal[0]),
                    abs(self.x - (goal[0] + map_size[0])))
            dy = min(abs(self.y - goal[1]),
                    abs(self.y + map_size[1] - goal[1]),
                    abs(self.y - (goal[1] + map_size[1])))
            return dx + dy
        else:
            # For non-wrapping maps, simple manhattan distance
            return abs(self.x - goal[0]) + abs(self.y - goal[1])
    
    # Get neighbors of the current node
    def get_neighbors(self, traverse: bool, blocked: Dict[Tuple[int, int], int] = {}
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
               neighbor_pos in blocked:
                continue
                
            neighbors.append((x, y))
        return neighbors
    
    # Get visible neighbors within a certain range
    def get_visible_neighbors(self, s_range: int, wrap: bool) -> Set[Tuple[int, int]]:
        visible = set()
        for dx in range(-s_range, s_range+1):
            for dy in range(-s_range, s_range+1):
                if wrap:
                    x, y = (self.x + dx) % map_size[0], (self.y + dy) % map_size[1]
                else:
                    x, y = self.x + dx, self.y + dy
                    if x < 0 or x >= map_size[0] or y < 0 or y >= map_size[1]:
                        continue
                if abs(dx) + abs(dy) <= s_range:
                    visible.add((x, y))
        return visible
    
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

    def __lt__(self, other):
        return self.score < other.score
    
class Snake:
    def __init__(self, name: str, body: List[List[int]] = [-1, -1]):
        self.name: str = name                               # Snake name
        self.body: List[List[int]] = [body]                 # Snake body
        self.direction: str = DIRECTIONS['RIGHT']           # Initial direction
        self.sight_range: int = 2                           # Sight range
        self.steps: int = 0                                 # Steps taken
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
        
    def flood_fill(self, start: Tuple[int, int], map_copy: List[List[int]]) -> bool:
        """
        Flood fill that checks if enough contiguous space is available from the start position.
        Returns True if there's enough space for the snake to move.
        """
        stack = [start]
        visited = {start}
        open_space_count = 0

        while stack:
            x, y = stack.pop()
            open_space_count += 1

            # Check neighbors
            for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                if self.traverse:
                    nx, ny = (x + dx) % map_size[0], (y + dy) % map_size[1]
                else:
                    nx, ny = x + dx, y + dy
                    if nx < 0 or nx >= map_size[0] or ny < 0 or ny >= map_size[1]:
                        continue

                next_pos = (nx, ny)
                # If the cell is empty and not visited, add it to the stack
                if map_copy[nx][ny] == 0 and next_pos not in visited:
                    visited.add(next_pos)
                    stack.append(next_pos)

        # Return True if the flood-filled area is large enough for the snake
        required_space = len(self.body)
        if open_space_count < required_space:
            print(f"Dead end detected! Available space: {open_space_count}, Required: {required_space}")
            
        return open_space_count >= required_space

    def is_dead_end(self) -> bool:
        """
        Checks if the current path leads to a dead-end.
        """
        if not self.path or len(self.path) < 2:
            return False
        
        # Create map copy with obstacles
        map_copy = [[0] * map_size[1] for _ in range(map_size[0])]
        
        # Mark obstacles on map
        if not self.traverse:
            for x, y in walls: 
                map_copy[x][y] = 1
        for x, y in self.body_set:
            map_copy[x][y] = 1
        for x, y in self.enemy_body_set:
            map_copy[x][y] = 1

        # Check from next position in path
        return not self.flood_fill(self.path[1], map_copy)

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
    def can_continue(self) -> bool:
        t0 = time.time()
        
        # No path to validate
        if not self.path:
            print("No path to validate")
            return False
            
        # Single position path
        if len(self.path) == 1:
            print("Reached end of path")
            return False

        # Multi-position path validation
        # 1. Check if head is at start of path
        if tuple(self.head) != self.path[0]:
            print(f"Head is not at the start of the path! Head: {self.head}, Path start: {self.path[0]}")
            return False
            
        # 2. Check if next position is a valid neighbor
        head_neighbors = Node(self.head[0], self.head[1]).get_neighbors(self.traverse)
        if self.path[1] not in head_neighbors:
            print(f"Next position is not a neighbor! Next: {self.path[1]}, Valid neighbors: {head_neighbors}")
            return False

        # 3. Validate each step in the path
        curr_tile = tuple(self.path[0])
        for i in range(1, len(self.path)):
            next_tile = tuple(self.path[i])

            # Check traversal constraints
            if not self.traverse:
                if next_tile in walls:
                    print(f"Path hits wall at {next_tile}")
                    return False
                # Check edge crossing in non-traverse mode
                if curr_tile[0] == 0 and next_tile[0] == map_size[0] - 1 or \
                curr_tile[0] == map_size[0] - 1 and next_tile[0] == 0 or \
                curr_tile[1] == 0 and next_tile[1] == map_size[1] - 1 or \
                curr_tile[1] == map_size[1] - 1 and next_tile[1] == 0:
                    print(f"Invalid edge crossing from {curr_tile} to {next_tile}")
                    return False
            else:
                # In traverse mode, verify movement is to adjacent tile or valid edge crossing
                dx = min((next_tile[0] - curr_tile[0]) % map_size[0], 
                        (curr_tile[0] - next_tile[0]) % map_size[0])
                dy = min((next_tile[1] - curr_tile[1]) % map_size[1],
                        (curr_tile[1] - next_tile[1]) % map_size[1])
                if dx + dy != 1:
                    print(f"Invalid movement from {curr_tile} to {next_tile}")
                    return False

            # Check for collisions
            if next_tile in self.body_set:
                print(f"Path collides with own body at {next_tile}")
                return False
            if next_tile in self.enemy_body_set:
                print(f"Path collides with enemy at {next_tile}")
                return False

            curr_tile = next_tile

        print(f"Path validation took {(time.time() - t0)*1000:.4f}ms")
        print("Path is valid and can be continued")
        return True
    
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
        if not self.can_continue():
            print("Exploring unvisited tiles")
            self.path = self.explore_unvisited_cooldown_based()

        # Dead end detection
        while self.is_dead_end():
            # Mark the next move as illegal and find an alternative path
            self.illegal_moves.add(self.path[-1])
            print(f"Dead end detected, illegal moves ({len(self.illegal_moves)}): {self.illegal_moves}")
            self.path = self.explore_unvisited_cooldown_based()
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
        if self.sight_range < 6 \
        or not self.traverse \
        or self.steps > 2000:        # Target both
            target_food = {**food, **superfood}
        elif self.sight_range == 6: # Eat food only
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

    # A* search algorithm
    def astar_search_food(self, start_pos: Tuple[int, int], goal_pos: Tuple[int, int],
                    avoid_food: Dict[Tuple[int, int], int]) -> List[Tuple[int, int]]:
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
            if time.time() - frame_start_time > time_limit:
                print("Time limit exceeded in A* search")
                break
        
        print("A* search time:", time.time() - t0)
        return []

    # Explore unvisited tiles based on cooldown values
    def explore_unvisited_cooldown_based(self) -> List[Tuple[int, int]]:
        t0 = time.time()

        # Get valid initial moves from current position
        valid_moves = Node(self.head[0], self.head[1]).get_neighbors(self.traverse)
        if not valid_moves:
            print("No valid initial moves available")
            return []
        max_cooldown = float('-inf')
        def get_score(current: Type['Node'], cooldown_positions: Set[Tuple[int, int]], max_cooldown: int) -> float:
            discovery_score = len(new_tiles) / (self.sight_range + 1)
            print(f"Node: {current.position}, Discovery: {discovery_score:.3f}")
            safety_score = 1.0
            if self.enemy_body_set:
                safety_score = min(abs(current.x - ex) + abs(current.y - ey) 
                                    for ex, ey in self.enemy_body_set) / max_distance
            cooldown_score = 1.0
            if current_pos in cooldown_positions:
                cooldown_score = 0.0
            elif cooldown_positions:
                cooldown_sum = sum(self.cooldown_map.get(pos, 0) \
                    for pos in current.get_visible_neighbors(self.sight_range, self.traverse))   # Sum of cooldown values for visible neighbors
                max_cooldown = cooldown_value \
                    if cooldown_sum > max_cooldown else max_cooldown        # Normalize cooldown sum for max cooldown found
                cooldown_score = 1 - (cooldown_sum / max_cooldown)        # Inverse cooldown score

            path_length = len(current.get_path())
            length_score = (path_length / self.unexplored_limit)
            body_distance = min(abs(current.x - bx) + abs(current.y - by) 
                                for bx, by in self.body_set) if not self.traverse \
                                else min((current.x - bx) % map_size[0] + (current.y - by) % map_size[1]
                                        for bx, by in self.body_set)
            body_penalty = 1.0 if body_distance <= self.sight_range else 0.0

            # Calculate final weighted score
            score = (0
                + 0.80 * discovery_score 
                + 0.15 * safety_score 
                + 0.40 * cooldown_score 
                - 0.10 * length_score 
                - 0.3 * body_penalty)
            return score
        
        # Initialize exploration tracking
        start_node = Node(self.head[0], self.head[1])
        seen_positions = set(start_node.get_visible_neighbors(self.sight_range, self.traverse))
        seen_positions.update(self.cooldown_map.keys())
        current_visible = seen_positions.copy()
        cooldown_positions = set(self.cooldown_map.keys())

        best_path = []
        best_score = float('-inf')
        max_distance = (map_size[0] + map_size[1]) // 2

        # Priority queue for A* search
        open_nodes = []
        heapq.heappush(open_nodes, (-best_score, start_node))
        closed_positions = {tuple(self.head)}

        while open_nodes and len(best_path) < self.unexplored_limit:
            if time.time() - frame_start_time > time_limit:
                break

            # Get the node with the highest score
            _, current = heapq.heappop(open_nodes)  # _ is where the score would be stored
            current_pos = current.position

            # Calculate newly visible area from this position
            pos_visible = set(current.get_visible_neighbors(self.sight_range, self.traverse))
            new_tiles = pos_visible - seen_positions

            # Check if we have found new unseen tiles  
            if new_tiles:
                # Update seen positions for this path
                seen_positions.update(new_tiles)

                # Calculate score components
                score = get_score(current, cooldown_positions, max_cooldown)

                # Update best path if better score found
                if score > best_score and len(current.get_path()) > 1:
                    best_score = score
                    best_path = current.get_path()

            # Explore valid neighbors
            for next_pos in current.get_neighbors(self.traverse):
                if next_pos in closed_positions:
                    continue

                # Validate move for non-traversable maps
                if not self.traverse:
                    if next_pos in self.body_set or next_pos in self.enemy_body_set:
                        continue

                neighbor = Node(next_pos[0], next_pos[1], current)

                # Calculate score for the neighbor
                score = get_score(neighbor, cooldown_positions, max_cooldown)

                heapq.heappush(open_nodes, (-score, neighbor))
                closed_positions.add(next_pos)

        if best_path:
            print(f"Found exploration path (score: {best_score:.3f}, length: {len(best_path)})")
            print(f"Discovered {len(seen_positions - current_visible)} new tiles")
        else:
            print("No suitable exploration path found")
            
        print(f"Exploration search time: {time.time() - t0:.3f}s")
        return best_path

import io, sys
async def agent_loop(server_address="localhost:8000", agent_name="student"):
    async with websockets.connect(f"ws://{server_address}/player") as websocket:
        # Receive information about static game properties
        await websocket.send(json.dumps({"cmd": "join", "name": agent_name}))

        # Get the initial state of the game and initialize globals
        global snake, frame_start_time, fps    # To modify global variables we need to declare them
        state = json.loads(await websocket.recv())
        initialize_globals(state)
        
        # Get the initial map data
        handle_new_state(state)
        
        while True:
            try:
                # Receive the current state of the game
                state = json.loads(await websocket.recv())
                frame_start_time = time.time()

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
                    update_move_statistics(time.time() - frame_start_time)
                        
                    # Display the map
                    display_map(state)

                    # Send the next direction
                    await websocket.send(json.dumps({"cmd": "key", "key": snake.direction}))
                    total_time = time.time() - frame_start_time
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
MIN_PROB_THRESHOLD: float = 0.10                    # Minimum probability to consider
MAX_PROB: float = 1.0                               # Maximum probability for any position

# Statistics variables
frame_start_time: float                             # Start time of current move
move_time: Set[float] = set()                       # Set to store move execution times
food_eaten: Dict[int, int] = {2: 0, 3: 0}           # Track food eaten by type (2:regular, 3:super)

# Initialize global variables
def initialize_globals(state: Dict[str, Any]):
    global map_size, frame_start_time, fps, time_limit, cooldown_value, \
           walls, food, superfood, snake
    
    frame_start_time = time.time()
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
    print(f"Steps: {state['step']} - Sig_Range: {state['range']} - Cooldown: {cooldown_value // (snake.sight_range * 2 + 1)}")
    print(f"Path: {snake.path}")
    print(f"Body: {snake.body}")
    print(f"Food: {food} - Superfood: {superfood} - Eaten: {food_eaten}")
    
    # Neighboards of head
    print(f"Neighbors: {Node(snake.head[0], snake.head[1]).get_neighbors(snake.traverse)}")
    print("Move: {}".format(snake.direction))

    print(f"Took {time.time() - dtime:.4f}s to display")

# Update data with state
def handle_new_state(state: Dict[str, Any]) -> bool:
    global walls, food, superfood, snake, map_size, cooldown_value
    
    # Game state: initial
    if state.keys() == {'size', 'map', 'fps', 'timeout', 'level'}:
        print("Initializing map data...")
        for x in range(map_size[0]):
            for y in range(map_size[1]):
                pos = (x, y)
                if state['map'][x][y] == TILES['WALL']:         # Wall positions
                    walls.add(pos)
                elif state['map'][x][y] == TILES['FOOD']:       # Food positions
                    food[pos] = TILES['FOOD']
                elif state['map'][x][y] == TILES['SUPERFOOD']:  # Superfood positions
                    superfood[pos] = TILES['SUPERFOOD']
        return True
    
    # Game state: playing
    if state.keys() == {'players', 'step', 'timeout', 'ts', 'name', 'body', 'sight', 'score', 'range', 'traverse'}:
        snake.update_body(state['body'])
        snake.traverse = state['traverse']
        snake.sight_range = state['range']
        snake.steps = state['step']
        # Initialize/update seen positions for this step
        seen_positions = set()

        # Track enemy positions we see this frame
        current_enemy_positions = set()

        cooldown = cooldown_value // (snake.sight_range * 2 + 1)
        # Handle sight data: update cooldown map, food, superfood, and enemy body
        for x, y_dict in state['sight'].items():
            for y, tile in y_dict.items():
                pos = (int(x), int(y))
                seen_positions.add(pos)
                snake.cooldown_map[pos] = cooldown

                # Update game state based on what we see
                if tile == TILES['FOOD']:
                    food[pos] = tile
                elif tile == TILES['SUPERFOOD']:
                    superfood[pos] = tile
                elif tile == TILES['SNAKE_BODY']:
                    if pos not in snake.body_set:
                        snake.add_enemy_body(pos, state['step'])
                        current_enemy_positions.add(pos)
                        snake.path = []  # Reset path if we see an enemy body
                    if pos in food:
                        food.pop(pos)
                        update_food_statistics(TILES['FOOD'])
                        snake.decrement_cooldown(food_eaten=True)
                    if pos in superfood:
                        superfood.pop(pos)
                        update_food_statistics(TILES['SUPERFOOD'])
                        snake.decrement_cooldown(food_eaten=True)
                elif tile == TILES['EMPTY']:
                    if pos in snake.enemy_body_set:
                        snake.remove_enemy_body(pos)
                    if pos in food:
                        food.pop(pos)
                        snake.decrement_cooldown(food_eaten=True)
                    if pos in superfood:
                        superfood.pop(pos)
                        snake.decrement_cooldown(food_eaten=True)
                elif tile == TILES['WALL']:
                    if pos in snake.enemy_body_set:
                        snake.remove_enemy_body(pos)

        # Update enemy body positions age for positions outside our vision
        snake.update_enemy_positions_age(state['step'])
        
        # Remove enemy body positions that we no longer see
        snake.decrement_cooldown()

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
    name = os.environ.get("NAME", "ChallengerMinhoca")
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


