#!/bin/bash

python3 server.py &

sleep 2

# Loop to run the command 10 times
for i in {1..10}
do
    echo "Running iteration $i..."
    python3 student_107322.py
    echo "Iteration $i complete."
done

echo "All 10 iterations completed."

killall python3