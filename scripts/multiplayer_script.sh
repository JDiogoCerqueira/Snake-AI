#!/bin/bash

#./multiplayer_script.sh -n <number of runs>
#./multiplayer_script.sh -n <number of runs> -v (to enable viewer)

# Configuration
DEFAULT_RUNS=10
PYTHON_CMD="python3"
SCORES_FILE="scores.txt"
CHECK_INTERVAL=1

# Parse arguments
usage() {
    echo "Usage: $0 [-n runs] [-v]"
    echo "  -n: Number of runs (default: $DEFAULT_RUNS)"
    echo "  -v: Enable viewer"
    exit 1
}

TOTAL_RUNS=$DEFAULT_RUNS
VIEWER=false

while getopts "n:vh" opt; do
    case $opt in
        n) TOTAL_RUNS=$OPTARG
           if ! [[ "$TOTAL_RUNS" =~ ^[0-9]+$ ]] || [ "$TOTAL_RUNS" -lt 1 ]; then
               echo "Error: Number of runs must be positive"
               usage
           fi
           ;;
        v) VIEWER=true ;;
        h) usage ;;
        *) usage ;;
    esac
done

# Function to check if game has ended
check_game_end() {
    local run_number=$1
    local server_output="server_output.tmp"
    grep -q "GAME OVER\|Game finished" "$server_output" 2>/dev/null
    return $?
}

# Function to extract scores
extract_scores() {
    local run_number=$1
    local server_output="server_output.tmp"

    # Try timeout format first
    local timeout_scores=$(grep "SCORE" "$server_output" | tail -n 2)
    if [[ ! -z "$timeout_scores" ]]; then
        local player1_line=$(echo "$timeout_scores" | head -n 1)
        local player2_line=$(echo "$timeout_scores" | tail -n 1)
        
        local player1_name=$(echo "$player1_line" | grep -o "SCORE [^:]*" | cut -d' ' -f2)
        local player1_score=$(echo "$player1_line" | grep -o ": [0-9]*" | cut -d' ' -f2)
        
        local player2_name=$(echo "$player2_line" | grep -o "SCORE [^:]*" | cut -d' ' -f2)
        local player2_score=$(echo "$player2_line" | grep -o ": [0-9]*" | cut -d' ' -f2)
        
        if [[ ! -z "$player1_name" && ! -z "$player1_score" && ! -z "$player2_name" && ! -z "$player2_score" ]]; then
            echo "$player1_name:$player1_score $player2_name:$player2_score"
            return
        fi
    fi

    # Try original format
    local score_lines=$(grep -A 2 "GAME OVER" "$server_output" | grep "Saving:")
    local player1_line=$(echo "$score_lines" | head -n 1)
    local player2_line=$(echo "$score_lines" | tail -n 1)
    
    local player1_name=$(echo "$player1_line" | grep -o "Saving: [^<]*" | cut -d' ' -f2)
    local player1_score=$(echo "$player1_line" | grep -o "<[0-9]*>" | tr -d '<>')
    local player2_name=$(echo "$player2_line" | grep -o "Saving: [^<]*" | cut -d' ' -f2)
    local player2_score=$(echo "$player2_line" | grep -o "<[0-9]*>" | tr -d '<>')
    
    if [[ ! -z "$player1_name" && ! -z "$player1_score" && ! -z "$player2_name" && ! -z "$player2_score" ]]; then
        echo "$player1_name:$player1_score $player2_name:$player2_score"
    fi

}

# Function to run a single game
run_game() {
    local run_number=$1
    local server_output="server_output.tmp"
    echo "Starting game $run_number of $TOTAL_RUNS"

    # Start processes with numbered output file
    $PYTHON_CMD server.py --players 2 > "$server_output" 2>&1 &
    server_pid=$!
    sleep 2

    # Players
    $PYTHON_CMD student_76758.py > /dev/null 2>&1 &
    player1_pid=$!
    
    $PYTHON_CMD student.py > /dev/null 2>&1 &
    player2_pid=$!

    # Viewer
    if $VIEWER; then
        $PYTHON_CMD viewer.py
    fi
    # Wait for completion
    while true; do
        if check_game_end $run_number; then
            sleep 2
            break
        fi
        sleep $CHECK_INTERVAL
    done

    # Process scores
    local scores=$(extract_scores $run_number)
    if [[ ! -z "$scores" ]]; then
        echo "Game $run_number: $scores" >> "$SCORES_FILE"
        echo "Game $run_number complete with scores: $scores"
    else
        echo "Game $run_number: Failed to extract scores" >> "$SCORES_FILE"
        echo "Game $run_number failed to extract scores"
    fi

    # Cleanup processes
    kill $server_pid $player1_pid $player2_pid 2>/dev/null
    sleep 1
}

# Add cleanup function at end of script
cleanup_temp_files() {
    echo "Cleaning up temporary files..."
    rm -f server_output_*.tmp
}

# Add trap for cleanup
trap cleanup_temp_files EXIT

# Initialize log files
echo "Scores from multiplayer test ($(date))" > "$SCORES_FILE"

# Run games
for ((i=1; i<=$TOTAL_RUNS; i++)); do
    run_game $i
    sleep 2
done


echo "Test complete. Results in $SCORES_FILE"