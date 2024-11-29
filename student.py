import asyncio, json, os, time, websockets, heapq
from typing import List, Tuple, Dict, Set, Any, Type, Optional, Union

# TODO LIST
# Mark unreachable foods that are on dead ends until traversal changes
# Search for a path to explore before eating food

# Map-related constants
NAME = "Chalenjour"
TILES = {'EMPTY': 0, 'WALL': 1, 'FOOD': 2, 'SUPERFOOD': 3, 'SNAKE_BODY': 4}
DIRECTIONS = {'UP': 'w', 'DOWN': 's', 'LEFT': 'a', 'RIGHT': 'd', 'DEFAULT': ''}
SIGHT_AREA = {2: 13, 3: 23, 4: 41, 5: 61, 6: 85}  # {range: area}
COLORS = {
        'head':  '\033[1;36;40m██\033[0m',  # cyan
        'body':  '\033[1;32;40m██\033[0m',  # green
        'enemy': '\033[1;34;40m██\033[0m',  # blue
        'wall':  '\033[1;37;40m██\033[0m',  # white
        'food':  '\033[1;31;40m██\033[0m',  # red
        'super': '\033[1;33;40m██\033[0m',  # yellow
        'path':  '\033[1;35;40m██\033[0m',  # magenta
        'cool':  '\033[91m██\033[0m',       # light red
        'empty': '  '
    }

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
    def get_neighbors(self, traverse: bool, blocked: Dict[Tuple[int, int], int] = {},
                 path_length: int = 0) -> List[Tuple[int, int]]:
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

            # Calculate which body segments will still be present after moving path_length steps! FUCKING GENIUS!
            remaining_body = set(map(tuple, snake.body[:-path_length]
                                if path_length < len(snake.body) else []))

            # Skip invalid positions
            if (not traverse and neighbor_pos in walls) or \
            neighbor_pos in remaining_body or \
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
        self.body: List[List[int, int]] = body              # Snake body
        self.direction: str = DIRECTIONS['RIGHT']           # Initial direction
        self.sight_range: int = 2                           # Sight range
        self.steps: int = 0                                 # Steps taken
        self.path: List[Tuple[int, int]] = []               # Path to follow
        self.cached_path: List[Tuple[int, int]] = []        # Cached path
        self.traverse: bool = True                          # Traverse mode
        self.cooldown_map: Dict[Tuple[int, int], int] = {}  # {pos: cooldown}
        self.unexplored_limit: int = 200                    # Limit of unexplored tiles
        self.illegal_moves: Set[Tuple[int, int]] = set()    # Set of illegal moves
        self.enemy_positions_age: \
                Dict[Tuple[int, int], int] = {}             # {pos: age}
        self.target_food: Dict[Tuple[int, int], int] = {}   # {pos: type}
        self.avoid_food: Dict[Tuple[int, int], int] = {}    # {pos: type}
        self.unreachable_food: Dict[Tuple[int, int],\
                                    Tuple[bool, int]] = {}  # {pos: (is_traversable, last_checked_step)}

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

    # Mark food as unreachable in current traversal state
    def mark_unreachable_food(self, food_pos: Tuple[int, int], is_traversable: bool):
        self.unreachable_food[food_pos] = (is_traversable, self.steps)

    # Check if food is reachable based on the current traversal state
    def is_food_reachable(self, food_pos: Tuple[int, int]) -> bool:
        if food_pos not in self.unreachable_food:
            return True
        marked_traversable, marked_step = self.unreachable_food[food_pos]
        # Clear unreachable mark if:
        #   Traversal state has changed since marking
        #   Food was marked more than 100 steps ago and traversal state is the same
        if marked_traversable != self.traverse or \
        (self.steps - marked_step > 100 and marked_traversable == self.traverse):
            self.unreachable_food.pop(food_pos)
            return True
            
        return False
    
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
        
    # Flood fill that checks if enough contiguous space is available from the start position.
    def flood_fill(self, start: Tuple[int, int]) -> Tuple[bool, int]:
        stack = [start]
        visited = {start}
        open_space_count = 0
        
        # Create map copy with obstacles
        map_copy = [[0] * map_size[1] for _ in range(map_size[0])]
        
        # Mark obstacles on map
        # Superfood target might change the traversability 
        is_superfood_target = self.path and tuple(self.path[-1]) in superfood if self.path else False
        traversabilty = self.traverse if self.traverse and not is_superfood_target else False
        if not traversabilty:
            for x, y in walls: 
                map_copy[x][y] = 1
        for x, y in self.body_set:
            map_copy[x][y] = 1
        for x, y in self.enemy_body_set:
            map_copy[x][y] = 1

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
            
        return (open_space_count >= required_space, open_space_count)

    # Checks if the current path leads to a dead-end.
    def is_dead_end(self) -> bool:
        if not self.path or len(self.path) < 2:
            return False
        # Check from next position in path
        return not self.flood_fill(self.path[1])[0]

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
        # Check if path exists and has enough elements
        if not isinstance(self.path, list) or len(self.path) < 2:
            self.direction = DIRECTIONS['DEFAULT']
            self.path = []  # Reset path to empty list
            return

        # Rest of the method remains the same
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
        # Get valid moves
        valid_moves = [ move for move in
                        Node(self.head[0], self.head[1]).
                        get_neighbors(self.traverse, blocked=self.body_set.union(self.enemy_body_set).union(self.illegal_moves),
                                      path_length=1)]   # 1, as this is a last resort move

        # Sorted moves by flood size
        valid_moves.sort(key=lambda move: self.flood_fill(move)[1], reverse=True)
        print(f"Valid moves: {valid_moves}")

        # Return the first valid move
        return valid_moves[:1]

    # Reset the list of illegal moves
    def reset_illegal_moves(self):
        if len(self.illegal_moves):
            self.illegal_moves.clear()

    # Check if the snake can move along the path
    def can_continue(self) -> bool:        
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

        print("Path is valid and can be continued")
        return True
    
    # Determine the next move
    def move(self):
        # Reset the list of illegal moves
        self.reset_illegal_moves()

        self.cached_path: List[Tuple[int, int]] = self.path

        # Pathfinding to food
        t0 = time.perf_counter()
        if food or superfood:
            print("Finding path to food")
            self.path = self.find_path_to_food()
            if not self.path:
                print("No path found to food")
                self.path = self.cached_path    # Restore the cached path
        remaining_frame_time = time_limit - (time.perf_counter() - frame_start_time)
        print(f"Time to find path to food: {(time.perf_counter() - t0)*1000:.4f}ms, {remaining_frame_time*1000:.4f}ms remaining")

        # If there's no path to follow, find a new one
        t0 = time.perf_counter()
        if not self.can_continue():
            print("Exploring unvisited tiles")
            self.path = self.explore_unvisited_cooldown_based()
            remaining_frame_time = time_limit - (time.perf_counter() - frame_start_time)
            print(f"Time to explore unvisited tiles: {(time.perf_counter() - t0)*1000:.4f}ms, {remaining_frame_time*1000:.4f}ms remaining")
        else:
            print("Continuing on current path")
            remaining_frame_time = time_limit - (time.perf_counter() - frame_start_time)
            print(f"Time to validate path: {(time.perf_counter() - t0)*1000:.4f}ms, {remaining_frame_time*1000:.4f}ms remaining")
            
        # Dead end detection
        t0 = time.perf_counter()
        if self.is_dead_end():
            self.illegal_moves.add(self.path[1])
            print(f"Illegal moves: {self.illegal_moves}")
            body_copy = self.body.copy()    # Backup body
            self.path = [body_copy[0]] + self.explore_unvisited_cooldown_based(self.find_valid_move()[:1], long_path=True)
            self.body = body_copy   # Restore body
        remaining_frame_time = time_limit - (time.perf_counter() - frame_start_time)
        print(f"Time to check for dead ends: {(time.perf_counter() - t0)*1000:.4f}ms, {remaining_frame_time*1000:.4f}ms remaining")

        # Move to the next tile
        if self.path and len(self.path) > 1:
            self.update_direction()
            return
        
        # If no path is found, find a valid move
        print("No path found, finding a valid move")
        t0 = time.perf_counter()
        self.reset_illegal_moves()  # Reset illegal moves so that we can attempt to find a valid move
        self.path = [self.head] + self.find_valid_move()[:1] # :List[Tuple[int, int], Tuple[int, int]]
        print(f"Time to find valid move: {(time.perf_counter() - t0)*1000:.4f}ms, {remaining_frame_time*1000:.4f}ms remaining")
        self.update_direction()

    # Find path to the closest food
    def find_path_to_food(self) -> List[Tuple[int, int]]:
        start_pos = self.head
        
        # Determine which food to target based on sight range
        if self.sight_range < 6 \
        or not self.traverse \
        or self.steps > 2000:        # Target both
            self.target_food = {pos: food_type 
                            for pos, food_type in {**food, **superfood}.items()
                            if self.is_food_reachable(pos)}
            self.avoid_food = {}
        elif self.sight_range == 6: # Eat food only
            self.target_food = {pos: food_type 
                            for pos, food_type in food.items()
                            if self.is_food_reachable(pos)}
            self.avoid_food = {**superfood}

        # No food to target
        if not self.target_food:
            return []
        
        # Find closest food using A*
        shortest_path: List[Tuple[int, int]] = []
        shortest_length = float('inf')
        best_space = -1

        for food_pos, food_type in self.target_food.items():    
            path = self.astar_search_food(start_pos, food_pos)
            if path:
                # Simulate final body position after eating food
                old_body = self.body.copy()
                future_body = []
                for i in range(len(path)-1):  # -1 because last position is where food is
                    future_body.append(path[i])
                future_body.extend(old_body[:-(len(path)-1)])  # Keep rest of body except what was moved
                self.body = future_body
                
                is_dead_end, available_space = self.flood_fill(food_pos)
                self.body = old_body  # Restore original body
                
                # Skip if path leads to a dead end
                if is_dead_end:
                    #self.mark_unreachable_food(food_pos, is_traversable=False)
                    pass    # TODO: make this work properly
                
                # Determine the type of food at the current position
                food_type = self.target_food[food_pos]
                
                # Minimum space required after eating
                min_space_needed = len(self.body) + (1 if food_type == TILES['FOOD'] else 2)
                
                # Space threshold for accepting a path
                # More lenient for regular food, stricter for superfood
                space_threshold = min_space_needed * (1.2 if food_type == TILES['FOOD'] else 1.5)
                
                print(f"Path to {food_pos}: space={available_space}, needed={min_space_needed}, threshold={space_threshold}")
                
                # Accept path if:
                # 1. Has enough space for basic movement
                # 2. Either has good amount of space or is our best option so far
                if available_space >= min_space_needed and \
                (available_space >= space_threshold or available_space > best_space):
                    if len(path) < shortest_length:
                        shortest_path = path
                        shortest_length = len(path)
                        best_space = available_space

        return shortest_path

    # A* search algorithm
    def astar_search_food(self, start_pos: Tuple[int, int],
                          goal_pos: Tuple[int, int]) -> List[Tuple[int, int]]:
        t0 = time.perf_counter()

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
                print(f"Found path to food in {(time.perf_counter() - t0)*1000:.4f}ms")
                return current.get_path()
            
            # Move current node from open to closed
            open_nodes.remove(current)
            open_positions.remove(current.position)
            closed_positions.add(current.position)
            
            # Get valid neighbors
            neighbors = current.get_neighbors(self.traverse, blocked=closed_positions.union(self.body_set).union(self.enemy_body_set).union(self.avoid_food),\
                                                path_length=len(current.get_path())-1) # -1 to exclude the head
            valid_neighbors = []
            
            for next_x, next_y in neighbors:
                neighbor_pos = (next_x, next_y)
                    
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
            
            # Only explore for 1/3 of the frame time
            remaining_frame_time = time_limit - (time.perf_counter() - frame_start_time)
            if remaining_frame_time < time_limit/3:
                print("Time limit exceeded in A* search")
                break
        
        return []

    # Explore unvisited tiles based on cooldown values
    def explore_unvisited_cooldown_based(self, path: List[Tuple[int, int]] = [], long_path: bool = False) -> List[Tuple[int, int]]:
        t0 = time.perf_counter()

        # If there's a path, continue exploring from the last position
        if path:
            self.body = path + self.body[:-len(path)]   # It's now a "virtual body"

        # Calculate score for each node
        def get_score(current: Type['Node'], cooldown_positions: Set[Tuple[int, int]], max_cooldown: int, \
                      long_path: bool = False) -> float:
            if long_path:
                return 1.0
            discovery_score = len(new_tiles) / (self.sight_range + 1)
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
                cooldown_score = 1 - (cooldown_sum / max_cooldown)          # Inverse cooldown score

            path_length = len(current.get_path())
            length_score = (path_length / self.unexplored_limit)            # Normalize path length
            body_distance = min(abs(current.x - bx) + abs(current.y - by) 
                                for bx, by in self.body_set) if not self.traverse \
                                else min((current.x - bx) % map_size[0] + (current.y - by) % map_size[1]
                                        for bx, by in self.body_set)
            body_penalty = 1.0 if body_distance <= self.sight_range else 0.0

            unwanted_food_penalty = (1 if current_pos in self.avoid_food else 0)

            # Calculate final weighted score
            score = (0
                + 0.40 * discovery_score            # discovery_score: promotes tiles that have more unseen tiles around them 
                + 0.15 * safety_score               # safety_score: promotes tiles that are further away from enemy bodies
                + 0.40 * cooldown_score             # cooldown_score: promotes tiles that have less cooldown values around them
                + 0.01 * length_score               # length_score: promotes shorter paths for short paths
                - 0.50 * body_penalty               # body_penalty: penalizes tiles that are too close to the snake's body
                - 0.40 * unwanted_food_penalty      # unwanted_food_penalty: penalizes tiles that have unwanted food
            )

            return score
        
        # Initialize exploration tracking
        start_node = Node(self.head[0], self.head[1])
        seen_positions = set(start_node.get_visible_neighbors(self.sight_range, self.traverse))
        seen_positions.update(self.cooldown_map.keys()) if not long_path else ()
        cooldown_positions = set(self.cooldown_map.keys())

        best_path = []
        best_score = float('-inf')
        max_distance = (map_size[0] + map_size[1]) // 2
        max_cooldown = float('-inf')

        # Priority queue for A* search
        open_nodes = []
        heapq.heappush(open_nodes, (-best_score, start_node))
        closed_positions = {tuple(self.head)}
        print(f"Exploring from {self.head}")

        while open_nodes:# and len(best_path) < self.unexplored_limit:
            # We only explore for 90% of the frame time to ensure we account for overhead
            if time.perf_counter() - frame_start_time > time_limit * 0.9:
                print("Time limit exceeded in exploration. Remaining time:", time_limit - (time.perf_counter() - frame_start_time))
                break

            # Get the node with the highest score
            _, current = heapq.heappop(open_nodes)  # _ is where the score would be stored
            current_pos = current.position

            # Calculate newly visible area from this position
            pos_visible = set(current.get_visible_neighbors(self.sight_range, self.traverse)) \
                            if not long_path else set()
            new_tiles = pos_visible - seen_positions

            # Check if we have found new unseen tiles  
            if new_tiles:
                # Update seen positions for this path
                seen_positions.update(new_tiles)

                # Calculate score components
                score = get_score(current, cooldown_positions, max_cooldown, long_path)

                # Update best path if better score found
                if score > best_score and len(current.get_path()) > 1:
                    best_score = score
                    best_path = current.get_path()

            # Explore valid neighbors
            for next_pos in current.get_neighbors(self.traverse, blocked=closed_positions.union(self.body_set).union(self.enemy_body_set),\
                                                    path_length=len(current.get_path())-1): # -1 to exclude the head
                neighbor = Node(next_pos[0], next_pos[1], current)

                # Calculate score for the neighbor
                score = get_score(neighbor, cooldown_positions, max_cooldown, long_path)
                heapq.heappush(open_nodes, (-score, neighbor))
                closed_positions.add(next_pos)

        if best_path:
            print(f"Found exploration path (score: {best_score:.3f}, length: {len(best_path)})")
            print(f"Path: {best_path}")
        else:
            print("No suitable exploration path found")
            
        print(f"Exploration search time: {(time.perf_counter() - t0)*1000:.3f}ms")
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
                frame_start_time = time.perf_counter()

                # Initialize output buffer
                output = io.StringIO()
                sys.stdout = output

                # Sync with the server, using a preemption time of 95% of the frame time
                async with asyncio.timeout(1/fps*.95):
                    
                    # Update the map data
                    if not handle_new_state(state):
                        continue
                    
                    # Move the snake
                    t0 = time.perf_counter()
                    snake.move()
                    if snake.path:
                        snake.path.pop(0)  # Remove the current head position to account for the next move
                    print(f"Time to find move: {(time.perf_counter() - t0)*1000:.4f}ms")                    
                        
                    # Display the map
                    if display_enabled:
                        display_map(state)

                    # Update move statistics    
                    update_move_statistics(time.perf_counter() - frame_start_time)

                    # Send the next direction
                    await websocket.send(json.dumps({"cmd": "key", "key": snake.direction}))
                    
                    total_time = time.perf_counter() - frame_start_time
                    print(f"Total time: {total_time*1000:.4f}ms\n")
                    print("*-*-"*20+"*")

                    # Output the buffer with guaranteed minimum lines
                    sys.stdout = sys.__stdout__
                    if output.tell() > 0:
                        output_text = output.getvalue()
                        lines = output_text.split('\n')
                        # Add padding lines if needed to reach 50 lines
                        if len(lines) < 75:
                            padding = [''] * (50 - len(lines))
                            output_text += '\n'.join(padding)
                        print(output_text)
                    output.close()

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
           walls, food, superfood, snake, display_enabled
    
    map_size = tuple(state['size'])
    walls = set()
    food = {}
    superfood = {}
    snake = None
    cooldown_value = map_size[0] * map_size[1] 
    display_enabled = True
    frame_start_time = time.perf_counter()
    fps = state['fps']
    time_limit = 1 / fps - 0.005 if display_enabled else 1 / fps
    snake = Snake(NAME)

# Update move statistics
def update_move_statistics(move_duration: float):
    global move_time
    remaining_frame_time = time_limit - (time.perf_counter() - frame_start_time)
    print(f"It took {move_duration*1000:.4f}ms to move, {remaining_frame_time*1000:.4f}ms remaining")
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
    t0 = time.perf_counter()

    border = 'O' if state['traverse'] else 'X'
    border_line = border * (map_size[0] * 2 + 2)
    
    # Build map rows
    rows = [border_line]
    head = tuple(snake.head)
    
    for y in range(map_size[1]):
        row = [border]
        for x in range(map_size[0]):
            pos = (x, y)
            if pos == head:
                tile = COLORS['head']
            elif pos in snake.body_set:
                tile = COLORS['body']
            elif pos in snake.enemy_body_set:
                tile = COLORS['enemy']
            elif pos in food:
                tile = COLORS['food']
            elif pos in superfood:
                tile = COLORS['super']
            elif pos in snake.path:
                tile = COLORS['path']
            elif pos in walls:
                tile = COLORS['wall']
            elif pos in snake.cooldown_map:
                tile = COLORS['cool']
            else:
                tile = COLORS['empty']
            row.append(tile)
        row.append(border)
        rows.append(''.join(row))
    
    rows.append(border_line)
    
    # Add status information
    info = [
        f"Snake {state['name']} - T[{state['traverse']}] - Score: {state['score']}",
        f"Steps: {state['step']} - Sig_Range: {state['range']} - Cooldown: {cooldown_value // (snake.sight_range * 2 + 1)}",
        f"Path[:5]: {snake.path[:5]} - P_Size: {len(snake.path)}",
        f"Body[:5]: {snake.body[:5]} - B_Size: {len(snake.body)}",
        f"Food: {food} - Superfood: {superfood} - Eaten: {food_eaten}",
        f"Neighbors: {Node(snake.head[0], snake.head[1]).get_neighbors(snake.traverse)}",
        f"Move: {snake.direction}"
    ]
    
    # Print everything at once
    print('\n'.join(rows + info))

    print(f"Took {time.perf_counter() - t0:.4f}s to display")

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
        return False
    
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
    global display_enabled

    if "--display" in sys.argv:
        display_enabled = True
        sys.argv.remove("--display")
    else:
        display_enabled = False

    # Get configuration from environment variables
    server = os.environ.get("SERVER", "localhost")
    port = os.environ.get("PORT", "8000")
    name = os.environ.get("NAME", NAME)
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


