# you need to have gnome-terminal installed to run this script
# sudo dnf install gnome-terminal
# after 330 seconds the script will kill all gnome-terminal processes

gnome-terminal -- bash -c "python3 server.py --players 2; exec bash" & 

sleep 2

gnome-terminal -- bash -c "python3 viewer.py; exec bash" &

sleep 2
gnome-terminal -- bash -c "python3 student_76758.py; exec bash" &

sleep 1
gnome-terminal -- bash -c "python3 student.py; exec bash" &


# Ctrl+C to kill all python3 processes
counter=330

while [ $counter -gt 0 ]; do
    # Erase the previous lines
    tput cuu 2  # Move the cursor up by 2 lines
    tput el     # Clear the line

    echo "Server stopping in $counter seconds"
    counter=$((counter-1))
    echo "Press [CTRL+C] to stop the server and the clients"
    trap "killall python3; killall gnome-terminal-server; exit" INT
    sleep 1
done

killall python3
killall gnome-terminal-server