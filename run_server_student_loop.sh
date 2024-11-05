#!/bin/bash

python server.py &

# Loop to run the command 10 times
for i in {1..10}
do
    echo "Running iteration $i..."
    python student_107322.py
    echo "Iteration $i complete."
done

echo "All 10 iterations completed."

killall python