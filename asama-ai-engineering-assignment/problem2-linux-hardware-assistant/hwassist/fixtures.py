"""Sample output from a Dell laptop (16 GB in 1 of 2 slots, NVMe SSD + HDD, Intel + NVIDIA GPU)."""
from .runner import FakeRunner

LSCPU = '{"lscpu":[{"field":"Architecture:","data":"x86_64"},{"field":"CPU(s):","data":"8"},{"field":"Model name:","data":"11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz"},{"field":"Thread(s) per core:","data":"2"},{"field":"Core(s) per socket:","data":"4"},{"field":"Socket(s):","data":"1"},{"field":"CPU max MHz:","data":"4200.0000"}]}'
LSBLK = '{"blockdevices":[{"name":"nvme0n1","size":512110190592,"type":"disk","rota":false,"tran":"nvme","model":"Samsung SSD 970 EVO 512GB","children":[{"name":"nvme0n1p1","size":536870912,"type":"part","rota":false,"tran":null,"model":null}]},{"name":"sda","size":1000204886016,"type":"disk","rota":true,"tran":"sata","model":"ST1000LM035"}]}'
FREE = """               total        used        free      shared  buff/cache   available
Mem:     17179869184  5368709120  4294967296   536870912  7516192768 10737418240
Swap:     2147483648           0  2147483648
"""
LSPCI = '''00:02.0 "VGA compatible controller" "Intel Corporation" "TigerLake-LP GT2 [Iris Xe Graphics]" -r01 "Dell" "Device 0a5c"
00:1f.3 "Audio device" "Intel Corporation" "Tiger Lake-LP Smart Sound Technology Audio Controller" -r20 "Dell" "Device 0a5c"
01:00.0 "3D controller" "NVIDIA Corporation" "GA107M [GeForce RTX 3050 Mobile]" -ra1 "Dell" "Device 0a5c"
'''
DMIDECODE_MEM = """# dmidecode 3.3
Handle 0x0031, DMI type 16, 23 bytes
Physical Memory Array
\tLocation: System Board Or Motherboard
\tUse: System Memory
\tError Correction Type: None
\tMaximum Capacity: 64 GB
\tError Information Handle: Not Provided
\tNumber Of Devices: 2

Handle 0x0032, DMI type 17, 40 bytes
Memory Device
\tSize: 16 GB
\tForm Factor: SODIMM
\tLocator: DIMM A
\tType: DDR4
\tSpeed: 3200 MT/s
\tSerial Number: 1234ABCD
\tConfigured Memory Speed: 3200 MT/s

Handle 0x0033, DMI type 17, 40 bytes
Memory Device
\tSize: No Module Installed
\tForm Factor: SODIMM
\tLocator: DIMM B
\tType: Unknown
\tSerial Number: Not Specified
"""
DMI = {"vendor": "Dell Inc.", "product": "Inspiron 15 5510", "bios_version": "1.14.0"}
OUTPUTS = {"lscpu": LSCPU, "lsblk": LSBLK, "free": FREE, "lspci": LSPCI, "dmidecode_memory": DMIDECODE_MEM}


def mock_runner(errors=None) -> FakeRunner:
    return FakeRunner(OUTPUTS, DMI, errors)
