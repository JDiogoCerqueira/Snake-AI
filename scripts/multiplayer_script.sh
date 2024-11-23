# Start gnome-terminal instances and store their PIDs
gnome-terminal -- bash -c "python3 server.py --players 2; exec bash" &
server_pid=$!
sleep 2

gnome-terminal -- bash -c "python3 viewer.py; exec bash" &
viewer_pid=$!
sleep 2

gnome-terminal -- bash -c "python3 student_76758.py; exec bash" &
student_76758_pid=$!
sleep 1

gnome-terminal -- bash -c "python3 student.py; exec bash" &
student_pid=$!
sleep 1

# Ctrl+C to kill all python3 processes
counter=330

while [ $counter -gt 0 ]; do
    # Erase the previous lines
    tput cuu 2  # Move the cursor up by 2 lines
    tput el     # Clear the line

    echo "Server stopping in $counter seconds"
    counter=$((counter-1))
    echo "Press [CTRL+C] to stop the server and the clients"
    trap "killall python3; kill $server_pid $viewer_pid $student_76758_pid $student_pid; exit" INT
    sleep 1
done

killall python3
kill $server_pid $viewer_pid $student_76758_pid $student_pid