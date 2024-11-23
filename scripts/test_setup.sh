# Permissões: sudo chmod +x test_setup.sh

# Permissões de su
if [ "$EUID" -ne 0 ]
  then echo "Tem de correr como super utilizador"
  exit
fi

# Desativar os cores 4,5,... até não ter mais cores
# Get the number of cores
ncores=$(nproc)
echo "Number of cores: $ncores"
for i in $(seq 3 $ncores)
do
    echo "Disabling core $i"
    echo 0 | tee /sys/devices/system/cpu/cpu$i/online
done

# echo 1 | tee /sys/devices/system/cpu/cpu4/online
# Alterar a frequência dos 3 primeiros cores
echo "Setting frequency to 2GHz"
cpupower frequency-set -u 2Ghz
echo "Frequency info"
cpupower frequency-info



