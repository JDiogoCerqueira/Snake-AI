import asyncio, json, os, time, websockets, heapq, getpass
from typing import List, Tuple, Dict, Set, Any, Type, Optional, Union
from datetime import datetime, timezone

# Map-related constants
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
        'narrow':'\033[1;30;40m██\033[0m',  # dark grey
        'empty': '  '
    }
    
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
    def get_neighbors(self, blocked: Dict[Tuple[int, int], int] = {},
                        future_body: Set[Tuple[int, int]] = set()) -> List[Tuple[int, int]]:
        neighbors = []
        for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            if snake.traverse:
                x, y = (self.x + dx) % map_size[0], (self.y + dy) % map_size[1] # Edge wrapping
                # Example: ((0, 0) + (-10, 0)) % (48, 24) = (38, 0)
            else:
                x, y = self.x + dx, self.y + dy
                if x < 0 or x >= map_size[0] or y < 0 or y >= map_size[1]:      # Out of bounds
                    continue
                
            neighbor_pos = (x, y)

            # Use future body positions if available
            body_set = (future_body or snake.body_set) if len(snake.body) > 2 \
                                                        else snake.body_set # To avoid initial body collision, as the neck is the tail, and will move to the head position, so it won't be considered in the future body positions

            # Skip invalid positions
            if (not snake.traverse and neighbor_pos in walls) or \
            neighbor_pos in body_set or \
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

class DeadEndHandler:
    def __init__(self, snake):
        self.snake = snake

    def is_in_danger(self) -> bool:
        """Check if the snake is in danger by evaluating accessible space and paths."""
        head = tuple(self.snake.head)
        is_accessible, accessible_space = self.snake.flood_fill_w_constraints(head)
        
        if not is_accessible or accessible_space < len(self.snake.body):
            print(f"Danger detected! Accessible space: {accessible_space}")
            return True

        return False

        
    def find_tail_chase_path(self) -> List[Tuple[int, int]]:
        """Try to find a path that leads to our tail"""
        tail_pos = tuple(self.snake.body[-1])
        tail_path = self.snake.astar_search(tuple(self.snake.head), tail_pos, is_tail=True)
        if not tail_path:
            print("Failed to find path to tail")        
        return tail_path
        
    def find_unwinding_path(self) -> List[Tuple[int, int]]:
        """Find a path that helps unwind the snake's body by moving towards open space"""
        head = tuple(self.snake.head)
        node = Node(head[0], head[1])
        
        def score_position(pos: Tuple[int, int]) -> float:
            # Try to build the longest path possible
            
            # Score based on path length
            path = [head, pos]
            current_pos = pos
            for _ in range(5):
                node = Node(current_pos[0], current_pos[1])
                next_moves = node.get_neighbors()
                if not next_moves:
                    break
                
                scored_next = [(pos, len(path)) for pos in next_moves if pos not in path]   # Avoid loops
                if not scored_next:
                    break
                
                scored_next.sort(key=lambda x: x[1], reverse=True)
                if scored_next[0][1] == 0:
                    break
                
                next_pos = scored_next[0][0]
                path.append(next_pos)
                current_pos = next_pos
            
            return len(path)
        
        # Get and score all valid neighbors
        neighbors = node.get_neighbors()
        if not neighbors:
            return []
            
        # Score each neighbor and sort by score
        scored_moves = [(pos, score_position(pos)) for pos in neighbors]
        scored_moves.sort(key=lambda x: x[1], reverse=True)
        
        # Build path from highest scoring direction
        if not scored_moves or scored_moves[0][1] == float('-inf'):
            return []
            
        path = [head, scored_moves[0][0]]
        current_pos = scored_moves[0][0]
        
        # Extend path, maintaining movement towards open space
        for _ in range(5):  # Limit path length to avoid overcommitting
            node = Node(current_pos[0], current_pos[1])
            next_moves = node.get_neighbors()
            if not next_moves:
                break
                
            # Score and sort next moves
            scored_next = [(pos, score_position(pos)) for pos in next_moves 
                        if pos not in path]  # Avoid loops
            if not scored_next:
                break
                
            scored_next.sort(key=lambda x: x[1], reverse=True)
            if scored_next[0][1] == float('-inf'):
                break
                
            next_pos = scored_next[0][0]
            path.append(next_pos)
            current_pos = next_pos
        
        return path
    
class Snake:
    def __init__(self, name: str, body: List[List[int]] = [-1, -1]):
        self.name: str = name                               # Snake name
        self.score: int = 0                                 # Snake score
        self.body: List[List[int, int]] = body              # Snake body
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
        self.enemy_head: Tuple[int, int] = ()               # Enemy head position
        self.target_food: Dict[Tuple[int, int], int] = {}   # {pos: type}
        self.avoid_food: Dict[Tuple[int, int], int] = {}    # {pos: type}
        self.unreachable_food: Dict[Tuple[int, int],\
                                    Tuple[bool, int]] = {}  # {pos: (is_traversable, last_checked_step)}
        self.future_body_positions: Dict[int,\
                                Set[Tuple[int, int]]] = {}  # Maps steps to predicted body positions
        self.dead_end_handler = DeadEndHandler(self)        # Dead end handler
    @property
    def head(self):
        return self.body[0]
    
    @property
    def tail(self):
        return self.body[-1]
    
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
        return self.length * 1.5

    # Mark food as unreachable in current traversal state
    def mark_unreachable_food(self, food_pos: Tuple[int, int], is_traversable: bool):
        self.unreachable_food[food_pos] = (is_traversable, self.steps)

    # Update body positions for future steps
    def update_future_positions(self, path: List[Tuple[int, int]]):
        future_body = []
        if path:
            future_body = (path[1::-1] + self.body)[:len(self.body)+1]
        else:
            future_body = snake.body
        self.future_body_positions[self.steps] = set(map(tuple, future_body))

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
    def flood_fill_w_constraints(self, start: Tuple[int, int],
                                        min_space: int = None,
                                        body: List[Tuple[int, int]] = []
                                        ) -> Tuple[bool, int, Set[Tuple[int, int]]]:
        """
        Recursive flood fill implementation with constraint propagation.
        
        Args:
            start: Starting position (x, y)
            min_space: Minimum required space (defaults to snake length + margin)
            
        Returns:
            Tuple of:
            - is_accessible (bool): Whether the area is safely accessible
            - accessible_space (int): Total accessible space
            - dead_ends (Set): Set of identified dead-end positions
        """
        body_set = body or self.body_set

        if min_space is None:
            min_space = len(self.body) + 2

        visited = set()
        dead_ends = set()

        def flood_fill_recursive(pos: Tuple[int, int], depth: int = 0) -> int:
            """
            Inner recursive function that performs the flood fill.
            Returns the number of accessible tiles from this position.
            """
            # Base cases
            if pos in visited:
                return 0
            if depth > min_space * 2:   # Limit recursion depth
                return 0
                
            visited.add(pos)
            neighbors = []
            space = 1  # Count current position
            
            if pos in superfood:
                traversability = False
            else:
                traversability = self.traverse
            # Get valid neighbors
            for dx, dy in [(0, 1), (1, 0), (0, -1), (-1, 0)]:
                if traversability:
                    next_x = (pos[0] + dx) % map_size[0]
                    next_y = (pos[1] + dy) % map_size[1]
                else:
                    next_x = pos[0] + dx
                    next_y = pos[1] + dy
                    if not (0 <= next_x < map_size[0] and 0 <= next_y < map_size[1]):
                        continue

                next_pos = (next_x, next_y)
                
                # Skip invalid positions
                if next_pos in visited or \
                next_pos in body_set or \
                next_pos in self.enemy_body_set or \
                (not traversability and next_pos in walls):
                    continue
                    
                neighbors.append(next_pos)
            
            # Dead end detection
            if len(neighbors) <= 1:
                dead_ends.add(pos)
                return space
                
            # Recursively explore neighbors
            for neighbor in neighbors:
                space += flood_fill_recursive(neighbor, depth + 1)
                
                # Early exit if we've found enough space
                if space >= min_space * 1.5:
                    return space
                    
            return space
        
        # Start the recursive flood fill
        accessible_space = flood_fill_recursive(start)
        is_accessible = accessible_space >= min_space
        
        """# If barely enough space, do additional safety checks
        if is_accessible and accessible_space < min_space * 1.2:
            dead_end_ratio = len(dead_ends) / accessible_space
            if dead_end_ratio > 0.3:  # If >30% is dead ends or narrow corridors
                is_accessible = False"""
                
        return is_accessible, accessible_space, dead_ends

    def is_safe_move(self, next_pos: Tuple[int, int], use_future_body: bool = False) -> bool:
        """
        Helper method to check if a move is safe using the recursive flood fill.
        """
        # Create future body set for checking
        if use_future_body:
            future_body = self.future_body_positions.get(self.steps, set()).remove(self.body[-1])   # Remove tail as it will move
        else:
            future_body = set(self.body[:-1])   # Remove tail as it will move
        future_body.add(next_pos)           # Add new head position
        
        # Check accessibility
        is_accessible, space, _ = self.flood_fill_w_constraints(next_pos, body=future_body)
                
        # Return True if the move is safe
        return is_accessible and space >= len(self.body) + 2
    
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
                        get_neighbors(blocked=self.illegal_moves)]

        # Sorted moves by flood size
        valid_moves.sort(key=lambda move: self.flood_fill_w_constraints(move)[1], reverse=True)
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
            print(f"Head is not at the start of the path! Body: {self.body}, Path start: {self.path[0]}")
            return False
            
        # 2. Check if next position is a valid neighbor
        head_neighbors = Node(self.head[0], self.head[1]).get_neighbors()
        if self.path[1] not in head_neighbors:
            print(f"Next position {self.path[1]} is not a valid neighbor")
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
    
    # Avoid 50/50 situations
    def avoid_5050(self):
        # A 50/50 situation is when the enemy's head is in a position that allows it to move in front of the snake
        if self.enemy_head:
            enemy_possible_moves = Node(self.enemy_head[0], self.enemy_head[1]).get_neighbors()
            self.illegal_moves.update(enemy_possible_moves)
            print(f"Enemy possible moves: {self.illegal_moves}")
            self.enemy_head = ()  # Reset enemy head

    # Determine the next move
    def move(self):

        # ----------------------------- Main logic -----------------------------
        # 1. Reset illegal moves
        self.reset_illegal_moves()

        # 2. Avoid 50/50 head-on collisions
        self.avoid_5050()

        # 3. Pathfinding to food
        t0 = datetime.now(timezone.utc).timestamp()
        if food or superfood:
            self.cached_path: List[Tuple[int, int]] = self.path
            self.path = self.find_path_to_food()
            if not self.path:
                self.path = self.cached_path    # Restore the cached path
        log_timing("Pathfinding to food", t0)
        
        # If there's no path to follow, find a new one
        t0 = datetime.now(timezone.utc).timestamp()
        if not self.can_continue():
            self.path = self.explore_unvisited_cooldown_based()
            log_timing("Explored unvisited tiles", t0)
        else:
            log_timing("Validating path", t0)   
        
        # Move to the next tile
        if self.path and len(self.path) > 1:
            self.update_direction()
            return
        
        # If no path is found, find a valid move
        t0 = datetime.now(timezone.utc).timestamp()
        print("No path found, finding a valid move")
        self.path = [self.head] + self.find_valid_move()[:1] # :List[Tuple[int, int], Tuple[int, int]]
        self.update_direction()
        log_timing("Valid move search", t0)


    # Find path to the closest food
    def find_path_to_food(self) -> List[Tuple[int, int]]:
        start_pos = self.head
        
        # Catch superfood so it doesn't get wasted
        is_late_game=(self.steps > 3000 - 30*len(superfood.keys()))

        # Filter food based on <sight_range> <traverse> and <late_game> conditions
        if self.sight_range < 5 or not self.traverse or is_late_game:
            self.target_food = {pos: food_type 
                            for pos, food_type in {**food, **superfood}.items()}
            self.avoid_food = {}
        elif self.sight_range >= 5:
            self.target_food = {pos: food_type 
                            for pos, food_type in food.items()}
            self.avoid_food = {**superfood}
        
        print(f"Target food: {self.target_food}")
        print(f"Avoid food: {self.avoid_food}")
        
        if not self.target_food:
            return []
        
        # Find closest safe food using A*
        best_path = []
        best_score = float('inf')  # Lower is better
        best_avail_space = 0

        # Sort food by Manhattan distance
        sorted_food = sorted(
            self.target_food.items(), 
            key=lambda x: Node(x[0][0], x[0][1]).manhattan_distance(start_pos, self.traverse)
        )
        
        for food_pos, _ in sorted_food[:2]:

            path = self.astar_search(start_pos, food_pos)
            if not path:
                continue
                
            # Calculate path score based available space
            is_accessible, avail_space, _ = self.flood_fill_w_constraints(food_pos)
            
            if not is_accessible:
                continue
                
            # Score considers both path length and available space
            path_score = len(path) - avail_space
            if path_score < best_score or \
            (path_score == best_score and avail_space > best_avail_space):  # Equal score, more space
                best_score = path_score
                best_avail_space = avail_space
                best_path = path
                print(f"Found better path to food. Length: {len(path)}, Space: {avail_space}")
        
        return best_path

    def astar_search(self,  start_pos: Tuple[int, int],
                            goal_pos: Tuple[int, int],
                            is_tail: bool = False) -> List[Tuple[int, int]]:
        t0 = datetime.now(timezone.utc).timestamp()
        time_ratio = 0.15 if is_tail else 0.90

        start = Node(start_pos[0], start_pos[1])
        start.h_cost = start.manhattan_distance(goal_pos, self.traverse)
        
        open_nodes = [start]
        open_positions = {start.position}
        closed_positions = set()
        
        # Track best path and space seen so far
        best_path = []
        best_space = 0
        
        while open_nodes:
            if get_remaining_time() < time_limit * time_ratio:
                print("Time limit exceeded in A* search")
                break

            current = min(open_nodes, key=lambda n: (n.f_cost, n.h_cost))

            # Update goal position for tail chase
            if is_tail:
                goal_pos = self.tail    

            # Update future body positions
            self.update_future_positions(current.get_path())

            # Check if we've reached the goal safely
            if current.position == goal_pos:
                # Verify the path is safe
                path = current.get_path()

                # Simulate future body positions
                self.update_future_positions(path)
                future_body = self.future_body_positions.get(self.steps, set())
                is_accessible, space, _ = self.flood_fill_w_constraints(goal_pos, min_space=len(self.body) + 2, body=future_body)
                
                if is_accessible and (not best_path or space > best_space):
                    best_path = path
                    best_space = space
                
                # Keep searching for potentially better paths
                if space < len(self.body) * 1.05:  # If space is tight, look for alternatives
                    open_nodes.remove(current)
                    open_positions.remove(current.position)
                    closed_positions.add(current.position)
                    continue
                    
                print(f"Found safe path to food in {(datetime.now(timezone.utc).timestamp() - t0)*1000:.4f}ms")
                print(f"Path: {path}, Space: {space}")
                return path
            
            open_nodes.remove(current)
            open_positions.remove(current.position)
            closed_positions.add(current.position)
            
            
            future_body = self.future_body_positions.get(self.steps, set())
            
            # Check for immediate dead ends
            if len(current.get_neighbors(future_body=future_body)) <= 1:
                continue
            
            neighbors = current.get_neighbors(
                blocked=closed_positions.union(self.avoid_food).union(self.illegal_moves),
                future_body=future_body
            )
            
            for next_x, next_y in neighbors:
                neighbor_pos = (next_x, next_y)
                new_g_cost = current.g_cost + 1
                neighbor = Node(next_x, next_y, current, new_g_cost)
                neighbor.h_cost = neighbor.manhattan_distance(goal_pos, self.traverse)
                
                if neighbor_pos in open_positions:
                    existing = next(n for n in open_nodes if n.position == neighbor_pos)
                    if existing.g_cost <= new_g_cost:
                        continue
                    open_nodes.remove(existing)
                    open_positions.remove(neighbor_pos)
                
                open_nodes.append(neighbor)
                open_positions.add(neighbor_pos)
            
        
        return best_path  # Return best path found, even if not optimal

    # Explore unvisited tiles based on cooldown values
    def explore_unvisited_cooldown_based(self, path: List[Tuple[int, int]] = [], long_path: bool = False) -> List[Tuple[int, int]]:
        t0 = datetime.now(timezone.utc).timestamp()
        
        # Setup initial state
        if path:
            self.body = path + self.body[:-len(path)]
        if long_path:
            print("Exploring for long path")
            self.reset_illegal_moves()

        def calculate_safety_score(node: Node, future_body: Set[Tuple[int, int]]) -> float:
            """Calculate how safe a position is based on available moves and space"""
            neighbors = node.get_neighbors(future_body=future_body)
            if not neighbors:
                return 0.0
                
            # Check immediate freedom of movement
            immediate_space = len(neighbors)
            if immediate_space <= 1:
                return 0.0
                
            # Check for space ahead
            forward_space = 0
            next_positions = set()
            current_positions = {node.position}
            
            # Look ahead up to 5 moves
            for _ in range(5):
                next_positions.clear()
                for pos in current_positions:
                    curr_node = Node(pos[0], pos[1])
                    next_positions.update(curr_node.get_neighbors(future_body=future_body))
                
                if not next_positions:
                    break
                    
                forward_space += len(next_positions)
                current_positions = next_positions.copy()
            
            return min(1.0, (forward_space + immediate_space) / (self.length * 2))

        def get_score(current: Node, cooldown_positions: Set[Tuple[int, int]], max_cooldown: int) -> float:
            # Get current path and simulate body movement
            path = current.get_path()
            if len(path) <= 1:
                return float('-inf')
                
            future_body = self.future_body_positions.get(self.steps, set())
            for pos in path[1:]:  # Skip current position
                future_body = {pos}.union(set(list(future_body)[:-1]))  # Move head, remove tail
                
            # Calculate safety score
            safety_score = calculate_safety_score(current, future_body)
            if safety_score == 0:
                return float('-inf')

            # Calculate exploration score components
            pos_visible = set(current.get_visible_neighbors(self.sight_range, self.traverse))
            new_tiles = pos_visible - seen_positions
            discovery_score = len(new_tiles) / (self.sight_range + 1)
            
            # Calculate cooldown score
            cooldown_score = 1.0
            if current.position in cooldown_positions:
                cooldown_score = 0.0
            elif cooldown_positions:
                visible_neighbors = current.get_visible_neighbors(self.sight_range, self.traverse)
                cooldown_sum = sum(self.cooldown_map.get(pos, 0) for pos in visible_neighbors)
                max_cooldown = cooldown_value if cooldown_sum > max_cooldown else max_cooldown
                cooldown_score = 1 - (cooldown_sum / max_cooldown)

            # Distance from body and walls
            if not self.traverse:
                body_distance = min(abs(current.x - bx) + abs(current.y - by) 
                                for bx, by in self.body_set)
            else:
                body_distance = min((current.x - bx) % map_size[0] + (current.y - by) % map_size[1]
                                for bx, by in self.body_set)
            body_penalty = 1.0 if body_distance <= self.sight_range else 0.0
            
            # Combine scores with weights
            return (0.4 * safety_score +
                    0.3 * discovery_score +
                    0.2 * cooldown_score -
                    0.1 * (len(path) / self.unexplored_limit) -  # Length penalty
                    0.2 * body_penalty)  # Body proximity penalty

        # Initialize exploration
        start_node = Node(self.head[0], self.head[1])
        seen_positions = set(start_node.get_visible_neighbors(self.sight_range, self.traverse))
        seen_positions.update(self.cooldown_map.keys())
        cooldown_positions = set(self.cooldown_map.keys())

        best_path = []
        best_score = float('-inf')
        max_cooldown = float('-inf')

        # Priority queue for exploration
        open_nodes = []
        heapq.heappush(open_nodes, (-best_score, start_node))
        closed_positions = {tuple(self.head)}.union(self.illegal_moves)

        while open_nodes and len(best_path) < self.unexplored_limit:
            if get_remaining_time() < time_limit * 0.5:
                print(f"Time limit approaching in exploration")
                break

            _, current = heapq.heappop(open_nodes)

            # Check dead-end
            is_accessible, _, _ = self.flood_fill_w_constraints(current.position)
            self.illegal_moves.add(current.position)
            if not is_accessible:
                continue

            # Score current position
            score = get_score(current, cooldown_positions, max_cooldown)
            if score > best_score:
                path = current.get_path()
                if len(path) > 1:  # Ensure path has at least two positions
                    best_score = score
                    best_path = path
                    print(f"Found better exploration path (score: {score:.3f})")

            # Explore neighbors
            self.update_future_positions(current.get_path())
            neighbors = current.get_neighbors(
                blocked=closed_positions,
                future_body=self.future_body_positions.get(self.steps, set().union(self.illegal_moves))
            )

            for next_pos in neighbors:
                neighbor = Node(next_pos[0], next_pos[1], current)
                score = get_score(neighbor, cooldown_positions, max_cooldown)
                if score != float('-inf'):
                    heapq.heappush(open_nodes, (-score, neighbor))
                closed_positions.add(next_pos)

        if best_path:
            print(f"Final exploration path score: {best_score:.3f}, length: {len(best_path)}")
        else:
            print("No suitable exploration path found, trying tail chase")
            best_path = self.dead_end_handler.find_tail_chase_path()
        
        print(f"Exploration search time: {(datetime.now(timezone.utc).timestamp() - t0)*1000:.3f}ms")
        return best_path


    
import io, sys
def print_output(output: io.StringIO, pad: bool = False):
    sys.stdout = sys.__stdout__
    if output.tell() > 0:
        output_text = output.getvalue()
        lines = output_text.split('\n')
        if len(lines) < 75 and pad:
            padding = [''] * (50 - len(lines))
            output_text += '\n'.join(padding)
        print(output_text)
    output.close()

async def agent_loop(server_address="localhost:8000", agent_name="student"):
    async with websockets.connect(f"ws://{server_address}/player") as websocket:
        # Receive information about static game properties
        await websocket.send(json.dumps({"cmd": "join", "name": agent_name}))

        # Get the initial state of the game and initialize globals
        global snake, frame_start_time  # To modify global variables we need to declare them

        state = json.loads(await websocket.recv())
        initialize_globals(state)
        
        # Get the initial map data
        handle_new_state(state)
        
        while True:
            try:
                # Set up output buffer
                output = io.StringIO()
                sys.stdout = output
                
                # Start timing immediately after receiving state
                state = json.loads(await websocket.recv())
                frame_start_time = datetime.now(timezone.utc).timestamp()
                
                # Process game state and make move
                if pad:=handle_new_state(state):
                    log_timing("State processing", frame_start_time)
                    snake.move()
                    if snake.path: snake.path.pop(0)
                    log_timing("Move calculation", frame_start_time)
                    
                    if display_enabled and get_remaining_time() > 0.001:
                            display_map(state)

                # Send move before timeout
                await websocket.send(json.dumps({"cmd": "key", "key": snake.direction}))    
                log_timing("Move sent", frame_start_time)

                # Output handling and statistics (after move is sent)
                print_output(output, pad)
            
            except websockets.exceptions.ConnectionClosedOK:
                print("Server has disconnected.")
                avg_time, max_time, food_stats = get_statistics()
                print(f"Average move time: {avg_time}")
                print(f"Maximum move time: {max_time}")
                print(f"Food eaten: {food_stats}")
                break
            except Exception as e:
                print_output(output)
                print(f"An error occurred: {e}")
                import traceback
                traceback.print_exc()

        print("Game over.")
        print_output(output)

# Global variables
# Map-related globals
walls: Set[Tuple[int, int]]                         # Set of wall positions
map_size: Tuple[int, int]                           # Map dimensions
previous_empty_tiles: Set[Tuple[int, int]]          # Set of empty tiles from previous frame

# Game-related globals
fps: int                                            # Frames per second
time_limit: float                                   # Time limit for pathfinding
move_deadline: float                                # Move deadline
alpha: float                                        # Stability factor for network delay

# Food-related globals
food: Dict[Tuple[int, int], int]                    # Dictionary of food positions and types
superfood: Dict[Tuple[int, int], int]               # Dictionary of superfood positions and types

# Snake-related globals
snake: Type['Snake']                                # Snake object
enemy_alive: bool                                   # Enemy snake status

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
            walls, food, superfood, snake, display_enabled, enemy_alive, previous_empty_tiles, \
            move_deadline, alpha, network_delay
    map_size = tuple(state['size'])
    walls = set()
    previous_empty_tiles = set((-1,-1))
    food = {}
    superfood = {}
    snake = None
    enemy_alive = True
    cooldown_value = map_size[0] * map_size[1] 
    #display_enabled = False
    frame_start_time = datetime.now(timezone.utc).timestamp()
    alpha = 0.1
    network_delay = 0.0
    time_limit = 1 / state['fps'] - 0.008 if display_enabled else 1 / state['fps'] - 0.005
    move_deadline = 0
    snake = Snake(NAME)

# Update move statistics
def update_move_statistics(move_duration: float):
    global move_time
    remaining_frame_time = time_limit - (datetime.now(timezone.utc).timestamp() - frame_start_time)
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
    t0 = get_current_time()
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
        if get_remaining_time() < 0.001:
            break
    
    rows.append(border_line)
    
    # Add status information
    info = [
        f"Snake {state['name']} - T[{state['traverse']}] - Score: {state['score']}",
        f"Steps: {state['step']} - Sig_Range: {state['range']} - Cooldown: {cooldown_value // (snake.sight_range * 2 + 1)}",
        f"Path[:5]: {snake.path[:5]} - P_Size: {len(snake.path)}",
        f"Body[:5]: {snake.body[:5]} - B_Size: {len(snake.body)}",
        f"Food: {food} - Superfood: {superfood} - Eaten: {food_eaten}",
        f"Neighbors: {Node(snake.head[0], snake.head[1]).get_neighbors()}",
        f"Move: {snake.direction}"
    ]
    
    # Print everything at once
    print('\n'.join(rows + info))

    log_timing("Map display", t0)

# Update data with state
def handle_new_state(state: Dict[str, Any]) -> bool:
    global walls, food, superfood, snake, map_size, cooldown_value, enemy_alive, previous_empty_tiles, move_deadline, network_delay
    
    state_keys = set(state.keys())

    # Synchronize local time with server time
    if 'ts' in state_keys:
        # Calculate network delay
        server_time = datetime.fromisoformat(state['ts'][:-1]).replace(tzinfo=timezone.utc).timestamp()
        
        # Update network delay estimate
        current_delay = frame_start_time - server_time
        network_delay = (1 - alpha) * network_delay + alpha * current_delay
        
        # Set deadline relative to current time
        move_deadline = frame_start_time + time_limit - network_delay * 1.1  # Add 10% safety margin
        
        print(f"Server time: {server_time:.4f}, Current time: {frame_start_time:.4f}, Network delay: {network_delay:.4f}")
        print(f"Deadline in: {move_deadline - frame_start_time:.4f}s")

    # Game state: playing
    if state_keys == {'players', 'step', 'timeout', 'ts', 'name', 'body', 'sight', 'score', 'range', 'traverse'}:
        print("STATE: Playing")
        
        snake.update_body(state['body'])
        snake.traverse = state['traverse']
        snake.sight_range = state['range']
        snake.steps = state['step']

        if len(state['players']) == 1:
            print("No enemy snake")
            enemy_alive = False
        else:
            # By default, assume the enemy snake is alive
            if snake.score + 10 < state['score']:   # If we get a big score increase, probably the enemy died
                print("Enemy snake died")
                enemy_alive = False
                snake.enemy_body_set.clear()
        snake.score = state['score']

        # Update cooldown value based on sight range        
        current_empty_tiles = set((-1,-1))
        cooldown = cooldown_value // (snake.sight_range * 2 + 1)

        # Handle sight data: update cooldown map, food, superfood, and enemy body
        for x, y_dict in state['sight'].items():
            for y, tile in y_dict.items():
                pos = (int(x), int(y))
                snake.cooldown_map[pos] = cooldown

                # Update game state based on what we see
                if tile == TILES['FOOD']:
                    food[pos] = tile
                    if pos in snake.enemy_body_set:
                        killed_enemy()
                elif tile == TILES['SUPERFOOD']:
                    superfood[pos] = tile
                    if pos in snake.enemy_body_set:
                        killed_enemy()
                elif tile == TILES['SNAKE_BODY']:
                    if pos not in snake.body_set and enemy_alive:
                        snake.add_enemy_body(pos, state['step'])
                        if pos in previous_empty_tiles:
                            snake.enemy_head = pos  # Update enemy head position
                            print(f"Enemy head: {snake.enemy_head}")
                        snake.path = []             # Reset path if we see an enemy body to adapt to the new situation
                    if pos in food:
                        food.pop(pos)
                        update_food_statistics(TILES['FOOD'])
                        snake.decrement_cooldown(food_eaten=True)
                    if pos in superfood:
                        superfood.pop(pos)
                        update_food_statistics(TILES['SUPERFOOD'])
                        snake.decrement_cooldown(food_eaten=True)
                elif tile == TILES['EMPTY']:
                    current_empty_tiles.add(pos)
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

        # Update previous empty tiles
        previous_empty_tiles = current_empty_tiles

        # Update enemy body positions age for positions outside our vision
        snake.update_enemy_positions_age(state['step'])

        if tuple(snake.head) in snake.enemy_body_set:
            killed_enemy()

        # Remove enemy body positions that we no longer see
        snake.decrement_cooldown()

        return True
    
    # Game state: initial
    if state_keys == {'size', 'map', 'fps', 'timeout', 'level'}:
        print("STATE: Initial")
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
    
    # Game over states
    if state_keys == {'players', 'step', 'timeout', 'ts'}:
        print("Game over")
        return False
    
    # Highscore state
    if state_keys == {'highscores'}:
        print(f"Leaderboard")
        for i, score in enumerate(state['highscores']):
            print(f"{i+1}. {score[0]} - {score[1]}")
        return False
     
    print("Invalid state data:", state)
    return False

# Handle enemy snake's death
def killed_enemy():
    global enemy_alive, snake
    enemy_alive = False
    snake.enemy_body_set.clear()

# Get remaining time until move deadline
def get_remaining_time():
    return move_deadline - datetime.now(timezone.utc).timestamp()

# Get current UTC timestamp in seconds
def get_current_time():
    return datetime.now(timezone.utc).timestamp()

# Log execution time and remaining time
def log_timing(description: str, start_time: float):
    current = datetime.now(timezone.utc).timestamp()
    execution_time = (current - start_time) * 1000
    remaining = get_remaining_time()
    print(f"OPERATION: {description} - TOOK {execution_time:.4f}ms, {remaining*1000:.4f}ms remaining")
    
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
    global display_enabled, NAME

    if "-t" in sys.argv:
        display_enabled = True
        sys.argv.remove("-t")
    else:
        display_enabled = False

    # DO NOT CHANGE THE LINES BELOW
    loop = asyncio.get_event_loop()
    SERVER = os.environ.get("SERVER", "localhost")
    PORT = os.environ.get("PORT", "8000")
    NAME = os.environ.get("NAME", getpass.getuser())
    loop.run_until_complete(agent_loop(f"{SERVER}:{PORT}", NAME))
    
    avg_time, max_time, food_stats = get_statistics()
    print(f"Average move time: {avg_time}")
    print(f"Maximum move time: {max_time}")
    print(f"Food eaten: {food_stats}")

if __name__ == "__main__":
    main()
