# Permissões: sudo chmod +x test_setup.sh

# Permissões de su
if [ "$EUID" -ne 0 ]
  then echo "Tem de correr como super utilizador"
  exit
fi

# Desativar os cores ncores..total_cores-1
# Get the number of cores to disable
if [ "$1" == "--cores" ]; then
    ncores=$2
else
    ncores=3
fi

echo "Disabling all cores except the first 4"
echo "Total cores: $ncores"
total_cores=$(nproc)
echo "Total cores: $total_cores"
for i in $(seq $ncores $((total_cores-1)));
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



