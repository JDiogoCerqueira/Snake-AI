# chmod +x restore_cpu.sh 

# Restore the CPU configuration
echo "Restaurar a configuração do CPU"

# Permissões de su
if [ "$EUID" -ne 0 ]
  then echo "Tem de correr como super utilizador"
  exit
fi

# Enable all cores
for cpu in /sys/devices/system/cpu/cpu[0-9]*; do    # [0-9]* matches any sequence of digits
  if [ "$(cat $cpu/online)" -eq 0 ]; then
    echo 1 | sudo tee $cpu/online
  fi
done

# Set the frequency of the 3 first cores to max
echo "Setting frequency to max"
cpupower frequency-set -g performance
echo "Frequency info"
cpupower frequency-info

exit 0