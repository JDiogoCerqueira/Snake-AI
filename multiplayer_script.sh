# you need to have gnome-terminal installed to run this script
# sudo dnf install gnome-terminal
# after 330 seconds the script will kill all gnome-terminal processes

gnome-terminal -- bash -c "python3 server.py --players 2; exec bash" & 

sleep 2

gnome-terminal -- bash -c "python3 viewer.py; exec bash" &

sleep 2

gnome-terminal -- bash -c "python3 student_107322.py; exec bash" &

sleep 1

gnome-terminal -- bash -c "python3 student_76758.py; exec bash" &

sleep 330

killall python3;
killall gnome-terminal-server